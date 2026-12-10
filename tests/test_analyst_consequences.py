"""Phase 7 full HTTP integration tests: hold capacity, analyst verdicts, INTERNAL holds, confirmed_fraud, freeze."""
from __future__ import annotations

import json

import httpx
import pytest

from nightwatch.app import create_app
from nightwatch.engine import Engine

from kit import internal, money, rule_json, ruleset_json, start_event, verdict

ACK = {"decision": "ACK", "reason_codes": ["NONE"], "matched_rules": [], "actions": []}

ACCTS2 = [
    {"account_id": "A-1", "customer_id": "C-1", "balance": 50000},
    {"account_id": "A-2", "customer_id": "C-2", "balance": 10000},
]

RULES = ruleset_json([
    rule_json(
        "R-FRAUD-PAYEE",
        "If the bank's analysts have confirmed this payee as a fraudster, then decline it as mule activity, freeze the account, and don't check any further rules.",
        priority=5,
    ),
    rule_json(
        "R-HOLD-5K",
        "If the amount is 5000 Taka or more, then hold it for the analysts as an account takeover, and keep checking the rest.",
        priority=10,
    ),
])


@pytest.fixture
async def client():
    engine = Engine()
    transport = httpx.ASGITransport(app=create_app(engine))
    async with httpx.AsyncClient(transport=transport, base_url="http://t") as c:
        c._engine = engine  # type: ignore[attr-defined]
        yield c


async def post(c: httpx.AsyncClient, ev: dict) -> httpx.Response:
    return await c.post("/decide", content=json.dumps(ev))


def boot_ev(hold_cap=2, gap_ms=80, rules=RULES, accounts=ACCTS2):
    e = start_event(accounts=accounts, rules=rules, hold_cap=hold_cap)
    e["config"]["gap_timeout_ms"] = gap_ms
    return e


# ==============================================================================
# 1. HOLD + ANALYST_VERDICT FRAUD -> release reservation + mark confirmed_fraud
# ==============================================================================
async def test_verdict_fraud_releases_hold_and_marks_confirmed_fraud(client):
    await post(client, boot_ev())
    # seq 2: TRANSFER 10000 to X-777 -> HOLD (available 50000 -> 40000)
    t2 = money("TRANSFER", 2, 10000, account="A-1", minute=5)
    t2["counterparty"]["account_id"] = "X-777"
    r2 = await post(client, t2)
    assert r2.json()["decision"] == "HOLD" and r2.json()["balance_after"] == 40000

    # seq 3: ANALYST_VERDICT FRAUD on seq 2 -> ACK, releases 10000 back to A-1 (50000), marks X-777
    r3 = await post(client, verdict(3, 2, "FRAUD"))
    assert r3.status_code == 200 and r3.json() == ACK
    s = client._engine.registry.get("S-1")
    assert s.accounts["A-1"].available == 50000
    assert s.decisions[2].hold_state == "RELEASED"
    assert "X-777" in s.confirmed_fraud

    # seq 4: Repeated FRAUD or LEGIT verdict on seq 2 -> idempotent no-op!
    assert (await post(client, verdict(4, 2, "FRAUD"))).json() == ACK
    assert (await post(client, verdict(5, 2, "LEGIT"))).json() == ACK
    assert s.accounts["A-1"].available == 50000

    # seq 6: Another customer (A-2) transfers to X-777 -> R-FRAUD-PAYEE triggers DECLINE + FREEZE!
    t6 = money("TRANSFER", 6, 100, account="A-2", minute=10)
    t6["counterparty"]["account_id"] = "X-777"
    r6 = await post(client, t6)
    b6 = r6.json()
    assert b6["decision"] == "DECLINE"
    assert b6["reason_codes"] == ["MULE_ACTIVITY"]
    assert b6["matched_rules"] == ["R-FRAUD-PAYEE"]
    assert b6["actions"] == [{"type": "FREEZE", "account_id": "A-2"}]
    assert b6["facts"]["counterparty.confirmed_fraud"] is True
    assert b6["balance_after"] == 10000

    # seq 7: A-2 is now permanently frozen -> money-out declined with ACCOUNT_FROZEN
    r7 = await post(client, money("BILL_PAY", 7, 10, account="A-2", minute=11))
    assert r7.json()["decision"] == "DECLINE" and r7.json()["reason_codes"] == ["ACCOUNT_FROZEN"]

    # seq 8: Money-in to frozen A-2 still succeeds!
    r8 = await post(client, money("SALARY_CREDIT", 8, 2500, account="A-2", minute=12))
    assert r8.json()["decision"] == "APPROVE" and r8.json()["balance_after"] == 12500


# ==============================================================================
# 2. HOLD + ANALYST_VERDICT LEGIT on INTERNAL transfer -> capture + credit receiver
# ==============================================================================
async def test_internal_hold_legit_credits_receiver_and_fraud_does_not(client):
    await post(client, boot_ev(hold_cap=5))
    # seq 2: INTERNAL 8000 A-1 -> A-2 -> HOLD (A-1: 42000, A-2: still 10000)
    r2 = await post(client, internal(2, 8000, sender="A-1", receiver="A-2", minute=5))
    assert r2.json()["decision"] == "HOLD" and r2.json()["balance_after"] == 42000
    s = client._engine.registry.get("S-1")
    assert s.accounts["A-2"].available == 10000

    # seq 3: LEGIT -> captures A-1 reservation and credits A-2 to 18000
    assert (await post(client, verdict(3, 2, "LEGIT"))).json() == ACK
    assert (s.accounts["A-1"].available, s.accounts["A-2"].available) == (42000, 18000)
    assert s.decisions[2].hold_state == "CAPTURED"
    assert s.total_available() + s.open_hold_total() == s.opening_total  # conserved!

    # Repeated LEGIT or FRAUD changes nothing
    await post(client, verdict(4, 2, "LEGIT"))
    await post(client, verdict(5, 2, "FRAUD"))
    assert (s.accounts["A-1"].available, s.accounts["A-2"].available) == (42000, 18000)
    # Note: FRAUD on seq 2 (even though already CAPTURED) STILL marks A-2 as confirmed_fraud!
    assert "A-2" in s.confirmed_fraud

    # seq 6: Another INTERNAL HOLD followed by FRAUD -> releases sender, never credits receiver
    await post(client, internal(6, 6000, sender="A-1", receiver="A-2", minute=15))
    # Wait: A-2 is now confirmed_fraud so seq 6 hits R-FRAUD-PAYEE (DECLINE + FREEZE)!
    assert s.accounts["A-1"].frozen is True


# ==============================================================================
# 3. FRAUD verdict on an APPROVED or DECLINED transfer still marks confirmed_fraud
# ==============================================================================
async def test_fraud_verdict_on_approved_transfer_marks_confirmed_fraud(client):
    await post(client, boot_ev())
    # seq 2: TRANSFER 1000 (< 5000) -> APPROVE (not HOLD)
    t2 = money("TRANSFER", 2, 1000, account="A-1", minute=5)
    t2["counterparty"]["account_id"] = "X-BAD"
    r2 = await post(client, t2)
    assert r2.json()["decision"] == "APPROVE" and r2.json()["balance_after"] == 49000

    # seq 3: FRAUD verdict on approved transfer -> no money refund, but X-BAD is now confirmed_fraud
    assert (await post(client, verdict(3, 2, "FRAUD"))).json() == ACK
    s = client._engine.registry.get("S-1")
    assert s.accounts["A-1"].available == 49000  # NOT refunded
    assert "X-BAD" in s.confirmed_fraud

    # seq 4: Next transfer to X-BAD is declined & frozen
    t4 = money("TRANSFER", 4, 500, account="A-1", minute=10)
    t4["counterparty"]["account_id"] = "X-BAD"
    r4 = await post(client, t4)
    assert r4.json()["decision"] == "DECLINE" and r4.json()["actions"] == [{"type": "FREEZE", "account_id": "A-1"}]


# ==============================================================================
# 4. Hold capacity per Dhaka hour, never refunded by verdict, HOLD_CAPACITY_EXCEEDED
# ==============================================================================
async def test_hold_capacity_per_dhaka_hour_not_refunded_by_verdict(client):
    await post(client, boot_ev(hold_cap=1))
    # Hour 23: seq 2 -> HOLD (uses 1/1 capacity)
    r2 = await post(client, money("TRANSFER", 2, 5000, account="A-1", ts="2026-12-10T23:10:00+06:00"))
    assert r2.json()["decision"] == "HOLD"

    # seq 3: FRAUD resolves seq 2, freeing balance back to 50000, but NOT freeing hour-23 capacity!
    await post(client, verdict(3, 2, "FRAUD"))
    assert client._engine.registry.get("S-1").accounts["A-1"].available == 50000

    # Hour 23: seq 4 (to a different payee X-2) -> HOLD_CAPACITY_EXCEEDED -> APPROVE, matched_rules kept
    t4 = money("TRANSFER", 4, 5000, account="A-1", ts="2026-12-10T23:55:00+06:00")
    t4["counterparty"]["account_id"] = "X-2"
    r4 = await post(client, t4)
    b4 = r4.json()
    assert b4["decision"] == "APPROVE"
    assert b4["reason_codes"] == ["HOLD_CAPACITY_EXCEEDED"]
    assert b4["matched_rules"] == ["R-HOLD-5K"]
    assert b4["balance_after"] == 45000

    # Hour 00 (next Dhaka hour after midnight): fresh capacity 1/1 -> HOLD succeeds again!
    t5 = money("TRANSFER", 5, 5000, account="A-1", ts="2026-12-11T00:01:00+06:00")
    t5["counterparty"]["account_id"] = "X-3"
    r5 = await post(client, t5)
    assert r5.json()["decision"] == "HOLD" and r5.json()["balance_after"] == 40000


# ==============================================================================
# 5. Verdict on future, skipped, non-money, or unknown ref_seq -> safe ACK no-op
# ==============================================================================
async def test_verdict_noop_on_future_skipped_and_non_money_ref_seq(client):
    await post(client, boot_ev(gap_ms=50))
    # seq 2 skipped (gap timeout); seq 3 is verdict for future seq 99, seq 4 for skipped seq 2, seq 5 for seq 1 (SESSION_START)
    r3 = await post(client, verdict(3, 99, "FRAUD"))
    r4 = await post(client, verdict(4, 2, "LEGIT"))
    r5 = await post(client, verdict(5, 1, "FRAUD"))
    assert r3.json() == ACK and r4.json() == ACK and r5.json() == ACK
    s = client._engine.registry.get("S-1")
    assert s.accounts["A-1"].available == 50000 and not s.confirmed_fraud
