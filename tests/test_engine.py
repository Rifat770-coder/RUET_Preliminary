from __future__ import annotations

import asyncio
import copy
import json

import httpx
import pytest
from pydantic import ValidationError

from nightwatch.app import create_app
from nightwatch.engine import ACK_BODY
from nightwatch.model.events import SessionStart, Transfer, to_event
from nightwatch.validation.schema import validate_event

from conftest import CUSTOMER, envelope, make_login, make_transfer

ACK = {"decision": "ACK", "reason_codes": ["NONE"], "matched_rules": [], "actions": []}


def start_event(sid="S-1", seq=1, accounts=None, version="R-1"):
    ts = "2026-12-10T22:30:00+06:00"
    e = envelope(seq, "SESSION_START", ts)
    e["session_id"] = sid
    e["config"] = {
        "night_start": ts, "night_end": "2026-12-11T04:00:00+06:00",
        "hold_capacity_per_hour": 5, "gap_timeout_ms": 1500,
        "accounts": accounts or [{"account_id": "A-113", "customer_id": "C-113", "balance": 80000}],
        "rules": {"version": version, "default": {"decision": "APPROVE", "reason": "NONE"},
                  "rules": [{"id": "R-1", "priority": 1, "enabled": True,
                             "text": "If the amount is 500000 Taka or more, then hold it for the analysts as an account takeover, and keep checking the rest."}]},
    }
    return e


def ev(e, sid="S-1"):
    e = copy.deepcopy(e)
    e["session_id"] = sid
    return e


@pytest.fixture
async def client():
    transport = httpx.ASGITransport(app=create_app(), raise_app_exceptions=False)
    async with httpx.AsyncClient(transport=transport, base_url="http://t") as c:
        yield c


async def post(c, e):
    return await c.post("/decide", content=json.dumps(e))


# ---------------- sessions ----------------
async def test_session_start_acks_exact_body(client):
    r = await post(client, start_event())
    assert r.status_code == 200 and r.content == ACK_BODY and r.json() == ACK


async def test_unknown_session_for_every_non_start_type(client):
    events = [
        envelope(1, "SESSION_END"),
        make_login(seq=1),
        make_transfer(seq=1),
        envelope(1, "SIM_SWAP") | {"customer": CUSTOMER},
        envelope(1, "ANALYST_VERDICT") | {"ref_seq": 1, "verdict": "LEGIT"},
        envelope(1, "RULES_UPDATE") | {"rules": start_event()["config"]["rules"]},
    ]
    for e in events:
        r = await post(client, e)
        assert (r.status_code, r.json()) == (400, {"error": "UNKNOWN_SESSION"}), e["type"]


async def test_unknown_session_does_not_create_one(client):
    await post(client, make_login(seq=1))
    # still unknown afterwards
    r = await post(client, make_login(seq=2))
    assert r.json() == {"error": "UNKNOWN_SESSION"}


NON_MONEY = {
    "LOGIN": make_login(seq=2),
    "DEVICE_CHANGE": envelope(2, "DEVICE_CHANGE") | {"customer": CUSTOMER, "old_device_id": "D-1", "new_device_id": "D-2"},
    "SIM_SWAP": envelope(2, "SIM_SWAP") | {"customer": CUSTOMER},
    "PASSWORD_RESET": envelope(2, "PASSWORD_RESET") | {"customer": CUSTOMER, "device_id": "D-1", "method": "SMS_OTP"},
    "BENEFICIARY_ADD": envelope(2, "BENEFICIARY_ADD") | {"customer": CUSTOMER, "beneficiary": {"account_id": "X-1", "bank": "B", "name": "N"}},
    "ANALYST_VERDICT": envelope(2, "ANALYST_VERDICT") | {"ref_seq": 1, "verdict": "FRAUD"},
    "RULES_UPDATE": envelope(2, "RULES_UPDATE") | {"rules": start_event(version="R-2")["config"]["rules"]},
    "SESSION_END": envelope(2, "SESSION_END"),
}


@pytest.mark.parametrize("etype", sorted(NON_MONEY))
async def test_non_money_events_ack(client, etype):
    await post(client, start_event())
    r = await post(client, NON_MONEY[etype])
    assert r.status_code == 200 and r.json() == ACK
    assert "balance_after" not in r.json() and "facts" not in r.json()


# ---------------- money events (Phase 1: validated, not processed) ----------------
async def test_money_event_unknown_account(client):
    await post(client, start_event())
    r = await post(client, make_transfer(seq=2, account_id="A-999"))
    assert (r.status_code, r.json()) == (400, {"error": "UNKNOWN_ACCOUNT"})


async def test_internal_counterparty_must_exist_external_need_not(client):
    await post(client, start_event())
    internal = make_transfer(seq=2, rail="INTERNAL")
    internal["counterparty"]["account_id"] = "A-404"
    r = await post(client, internal)
    assert (r.status_code, r.json()) == (400, {"error": "UNKNOWN_ACCOUNT"})
    external = make_transfer(seq=2)  # counterparty X-771, NPSB: not our account list
    r = await post(client, external)
    assert r.status_code == 200 and r.json()["decision"] == "APPROVE"  # external payee needs no A- account


async def test_rejected_money_event_does_not_consume_seq(client):
    await post(client, start_event())
    assert (await post(client, make_transfer(seq=2, account_id="A-999"))).status_code == 400
    r = await post(client, make_transfer(seq=2))  # seq 2 still free
    assert r.status_code == 200 and r.json()["balance_after"] == 65000


# ---------------- 400 consumes nothing ----------------
async def test_invalid_event_does_not_take_its_seq(client):
    await post(client, start_event())
    r = await post(client, make_login(seq=2, success="no"))
    assert r.status_code == 400
    r = await post(client, make_login(seq=2))
    assert r.status_code == 200 and r.json() == ACK


# ---------------- idempotency basics ----------------
async def test_duplicate_returns_identical_bytes(client):
    await post(client, start_event())
    a = await post(client, make_login(seq=2))
    b = await post(client, make_login(seq=2) | {"received_at": "2026-12-10T23:59:59+06:00"})
    assert a.content == b.content and b.status_code == 200


async def test_same_seq_different_payload_is_mismatch(client):
    await post(client, start_event())
    await post(client, make_login(seq=2))
    r = await post(client, make_login(seq=2, success=True))
    assert (r.status_code, r.json()) == (409, {"error": "PAYLOAD_MISMATCH"})


async def test_duplicate_session_start_does_not_reset_night(client):
    await post(client, start_event())
    again = await post(client, start_event())
    assert again.status_code == 200 and again.content == ACK_BODY
    engine = client._transport.app.state.engine
    engine.registry.get("S-1").accounts["A-113"].available -= 5  # mutate
    await post(client, start_event())  # duplicate must not reset
    assert engine.registry.get("S-1").accounts["A-113"].available == 79995


async def test_second_session_start_new_seq_is_rejected_without_reset(client):
    await post(client, start_event())
    r = await post(client, start_event(seq=2))
    assert (r.status_code, r.json()) == (409, {"error": "PAYLOAD_MISMATCH"})


async def test_stored_response_survives_ruleset_change(client):
    await post(client, start_event())
    first = await post(client, make_login(seq=2))
    await post(client, NON_MONEY["RULES_UPDATE"] | {"seq": 3})
    assert (await post(client, make_login(seq=2))).content == first.content


# ---------------- isolation ----------------
async def test_sessions_are_isolated(client):
    await post(client, start_event("S-A", accounts=[{"account_id": "A-1", "customer_id": "C-1", "balance": 10}]))
    await post(client, start_event("S-B", accounts=[{"account_id": "A-1", "customer_id": "C-1", "balance": 99}], version="R-B"))
    engine = client._transport.app.state.engine
    a, b = engine.registry.get("S-A"), engine.registry.get("S-B")
    assert a is not b and a.accounts["A-1"] is not b.accounts["A-1"]
    assert (a.accounts["A-1"].available, b.accounts["A-1"].available) == (10, 99)
    await post(client, ev(NON_MONEY["RULES_UPDATE"] | {"seq": 2}, "S-A") | {"rules": start_event(version="R-A2")["config"]["rules"]})
    assert a.ruleset.version == "R-A2" and b.ruleset.version == "R-B"
    await post(client, ev(NON_MONEY["SESSION_END"] | {"seq": 3}, "S-A"))
    assert a.ended and not b.ended
    # same seq in different sessions is independent
    ra = await post(client, ev(make_login(seq=4), "S-A"))
    rb = await post(client, ev(make_login(seq=4, success=True), "S-B"))
    assert ra.status_code == 200 and rb.status_code == 200
    # account unknown in one session but known in another
    r = await post(client, ev(make_transfer(seq=5, account_id="A-113"), "S-B"))
    assert r.json() == {"error": "UNKNOWN_ACCOUNT"}


async def test_many_concurrent_sessions(client):
    async def night(i):
        sid = f"S-{i}"
        r1 = await post(client, start_event(sid, accounts=[{"account_id": f"A-{i}", "customer_id": "C", "balance": i}]))
        r2 = await post(client, ev(make_login(seq=2), sid))
        return r1.status_code, r2.status_code
    results = await asyncio.gather(*(night(i) for i in range(60)))
    assert all(r == (200, 200) for r in results)
    engine = client._transport.app.state.engine
    assert len(engine.registry) == 60
    assert all(engine.registry.get(f"S-{i}").accounts[f"A-{i}"].available == i for i in range(60))


# ---------------- Night 0 non-money replay (expected values read from the file) ----------------
async def test_night0_non_money_events(client, night0):
    for d in night0["deliveries"]:
        if d["event"]["type"] in {"TRANSFER", "MFS_CASHOUT", "CARD_TXN", "BILL_PAY"}:
            continue
        r = await post(client, d["event"])
        assert r.status_code == d["status"], d["event"]["seq"]
        assert r.json() == d["body"], d["event"]["seq"]


# ---------------- structured errors ----------------
async def test_unexpected_exception_is_structured_500():
    class Boom:
        async def handle(self, event):
            raise RuntimeError("boom")

    transport = httpx.ASGITransport(app=create_app(Boom()), raise_app_exceptions=False)
    async with httpx.AsyncClient(transport=transport, base_url="http://t") as c:
        r = await c.post("/decide", content=json.dumps(make_login(seq=1)))
    assert (r.status_code, r.json()) == (500, {"error": "INTERNAL_ERROR"})


async def test_404_is_json(client):
    r = await client.get("/nope")
    assert r.status_code == 404 and r.json() == {"error": "HTTP_ERROR"}


# ---------------- typed models ----------------
def test_typed_models():
    s = to_event(validate_event(start_event()))
    assert isinstance(s, SessionStart) and s.config.accounts[0].balance == 80000
    t = to_event(validate_event(make_transfer()))
    assert isinstance(t, Transfer) and t.counterparty.first_seen is None and t.memo == "invest bonus"
    with pytest.raises(ValidationError):
        t.amount = 1  # frozen
    with pytest.raises(ValidationError):
        Transfer.model_validate(make_transfer() | {"amount": True})  # strict: bool is not int
