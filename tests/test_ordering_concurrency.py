"""Phase 6 tests: ordering, duplicates, mismatches, gap timeout, STALE_SEQ, and adversarial concurrency."""
from __future__ import annotations

import asyncio
import copy
import json
import time

import httpx
import pytest

from nightwatch.app import create_app
from nightwatch.engine import Engine
from nightwatch.errors import ApiError
from nightwatch.validation.schema import validate_event

from kit import money, rule_json, ruleset_json, rules_update, start_event


def start_fast(sid="S-1", balance=80000, gap_ms=80, rules=None):
    e = start_event(
        sid=sid,
        accounts=[{"account_id": "A-113", "customer_id": "C-113", "balance": balance}],
        rules=rules or ruleset_json(),
    )
    e["config"]["gap_timeout_ms"] = gap_ms
    return e


async def post(c: httpx.AsyncClient, event: dict) -> httpx.Response:
    return await c.post("/decide", content=json.dumps(event))


@pytest.fixture
async def client():
    engine = Engine()
    transport = httpx.ASGITransport(app=create_app(engine))
    async with httpx.AsyncClient(transport=transport, base_url="http://t") as c:
        c._engine = engine  # type: ignore[attr-defined]
        yield c


# ==============================================================================
# 1. Night 0 full replay WITH concurrent OOO wave [4, 3]
# ==============================================================================
async def test_night0_full_ooo_replay(client, night0):
    deliveries = night0["deliveries"]
    # seq 1, 2 sequential
    for d in deliveries[:2]:
        r = await post(client, d["event"])
        assert r.status_code == d["status"] and r.json() == d["body"]

    # wave 0: ooo order [4, 3] -> send seq 4 first, then seq 3 after 30ms stagger
    d3, d4 = deliveries[2], deliveries[3]

    async def send_delayed(ev, delay):
        await asyncio.sleep(delay)
        return await post(client, ev)

    r4, r3 = await asyncio.gather(
        send_delayed(d4["event"], 0.0),
        send_delayed(d3["event"], 0.03),
    )
    assert r3.status_code == d3["status"] and r3.json() == d3["body"]
    assert r4.status_code == d4["status"] and r4.json() == d4["body"]

    # Verify history recorded in strict logical seq order [1, 2, 3, 4]
    session = client._engine.registry.get("S-014")
    assert [e.seq for e in session.history.entries] == [1, 2, 3, 4]

    # seq 5, 6, 7 sequential
    for d in deliveries[4:]:
        r = await post(client, d["event"])
        assert r.status_code == d["status"]
        body = r.json()
        for k in ("decision", "reason_codes", "matched_rules", "actions", "balance_after", "facts"):
            if k in d["body"]:
                assert body[k] == d["body"][k], f"seq {d['event']['seq']} field {k}"


# ==============================================================================
# 2. Out-of-order rules update does NOT affect earlier seq
# ==============================================================================
async def test_ooo_rules_update_does_not_leak_to_earlier_seq(client):
    await post(client, start_fast(gap_ms=200))
    # seq 3 is RULES_UPDATE that declines >= 1000; arrives BEFORE seq 2 (TRANSFER 5000)
    decline_rule = ruleset_json([
        rule_json("R-1", "If the amount is 1000 Taka or more, then decline it as mule activity, and don't check any further rules.", 10)
    ], version="R-2")
    upd = rules_update(3, decline_rule, minute=2)
    tx2 = money("TRANSFER", 2, 5000, minute=1)

    async def delayed(ev, delay):
        await asyncio.sleep(delay)
        return await post(client, ev)

    r3, r2 = await asyncio.gather(delayed(upd, 0.0), delayed(tx2, 0.03))
    assert r2.status_code == 200 and r2.json()["decision"] == "APPROVE"  # old ruleset!
    assert r3.status_code == 200 and r3.json()["decision"] == "ACK"
    # seq 4 sees the new ruleset
    r4 = await post(client, money("TRANSFER", 4, 5000, minute=3))
    assert r4.json()["decision"] == "DECLINE"


# ==============================================================================
# 3. Duplicate & Mismatch while buffered in OOO queue
# ==============================================================================
async def test_concurrent_duplicate_and_mismatch_while_buffered(client):
    await post(client, start_fast(gap_ms=200))
    tx2 = money("TRANSFER", 2, 1000, minute=1)
    tx3 = money("TRANSFER", 3, 2000, minute=2)
    tx3_dup = copy.deepcopy(tx3) | {"received_at": "2026-12-10T23:59:59+06:00"}
    tx3_bad = money("TRANSFER", 3, 9999, minute=2)

    async def step(ev, delay):
        await asyncio.sleep(delay)
        return await post(client, ev)

    r3_a, r3_b, r3_bad, r2 = await asyncio.gather(
        step(tx3, 0.0),
        step(tx3_dup, 0.015),   # arrives while seq 3 is still buffered
        step(tx3_bad, 0.025),   # different payload while seq 3 is buffered -> immediate 409
        step(tx2, 0.05),        # unblocks seq 3
    )
    assert r2.status_code == 200 and r2.json()["balance_after"] == 79000
    assert r3_a.status_code == 200 and r3_b.status_code == 200
    assert r3_a.content == r3_b.content and r3_a.json()["balance_after"] == 77000
    assert r3_bad.status_code == 409 and r3_bad.json() == {"error": "PAYLOAD_MISMATCH"}
    # Balance deducted only ONCE for seq 3
    assert client._engine.registry.get("S-1").accounts["A-113"].available == 77000


# ==============================================================================
# 4. Missing sequence gap, multi-slot gap timeout, and STALE_SEQ
# ==============================================================================
async def test_gap_timeout_and_stale_seq(client):
    await post(client, start_fast(gap_ms=80))
    t0 = time.monotonic()
    # seq 2 is dropped; send seq 3
    r3 = await post(client, money("TRANSFER", 3, 1000, minute=3))
    elapsed_ms = (time.monotonic() - t0) * 1000
    assert r3.status_code == 200 and r3.json()["balance_after"] == 79000
    assert 60 <= elapsed_ms < 500

    # Late copy of dropped seq 2 arrives -> 409 STALE_SEQ, no mutation, not in history
    r2_late = await post(client, money("TRANSFER", 2, 5000, minute=2))
    assert r2_late.status_code == 409 and r2_late.json() == {"error": "STALE_SEQ"}
    s = client._engine.registry.get("S-1")
    assert s.accounts["A-113"].available == 79000
    assert [e.seq for e in s.history.entries] == [1, 3]


async def test_multi_slot_gap_does_not_multiply_timeout(client):
    await post(client, start_fast(gap_ms=80))
    t0 = time.monotonic()
    # Drop seq 2, 3, 4, 5, 6 (5 consecutive missing slots!); send seq 7
    r7 = await post(client, money("TRANSFER", 7, 1000, minute=7))
    elapsed_ms = (time.monotonic() - t0) * 1000
    assert r7.status_code == 200 and r7.json()["balance_after"] == 79000
    # Must wait ~1 * 80ms, NOT 5 * 80ms!
    assert elapsed_ms < 250
    for stale in range(2, 7):
        r = await post(client, money("TRANSFER", stale, 100, minute=stale))
        assert r.status_code == 409 and r.json() == {"error": "STALE_SEQ"}


# ==============================================================================
# 5. Adversarial concurrent withdrawals on the same account
# ==============================================================================
async def test_adversarial_two_simultaneous_withdrawals_never_overdraw(client):
    await post(client, start_fast(balance=80000, gap_ms=150))
    # Two withdrawals of 60000 each arrive simultaneously (seq 3 even arrives slightly first)
    w2 = money("TRANSFER", 2, 60000, minute=2)
    w3 = money("TRANSFER", 3, 60000, minute=3)

    async def go(ev, d):
        await asyncio.sleep(d)
        return await post(client, ev)

    r3, r2 = await asyncio.gather(go(w3, 0.0), go(w2, 0.01))
    assert r2.status_code == 200 and r2.json()["decision"] == "APPROVE"
    assert r2.json()["balance_after"] == 20000
    assert r3.status_code == 200 and r3.json()["decision"] == "DECLINE"
    assert r3.json()["reason_codes"] == ["INSUFFICIENT_FUNDS"]
    assert r3.json()["balance_after"] == 20000
    assert client._engine.registry.get("S-1").accounts["A-113"].available == 20000


async def test_adversarial_30_shuffled_concurrent_withdrawals_exact_seq_order(client):
    await post(client, start_fast(balance=10000, gap_ms=300))
    seqs = list(range(2, 32))
    # Send in reverse order simultaneously!
    responses = await asyncio.gather(*(
        post(client, money("TRANSFER", s, 1000, minute=s)) for s in reversed(seqs)
    ))
    by_seq = {s: r.json() for s, r in zip(reversed(seqs), responses)}
    # Exactly seq 2..11 approve, seq 12..31 decline with INSUFFICIENT_FUNDS
    for s in range(2, 12):
        assert by_seq[s]["decision"] == "APPROVE"
        assert by_seq[s]["balance_after"] == 10000 - (s - 1) * 1000
    for s in range(12, 32):
        assert by_seq[s]["decision"] == "DECLINE"
        assert by_seq[s]["reason_codes"] == ["INSUFFICIENT_FUNDS"]
        assert by_seq[s]["balance_after"] == 0
    assert client._engine.registry.get("S-1").accounts["A-113"].available == 0


# ==============================================================================
# 6. Concurrent different sessions do NOT block each other
# ==============================================================================
async def test_gap_in_session_a_does_not_block_session_b(client):
    await post(client, start_fast(sid="S-A", gap_ms=250))
    await post(client, start_fast(sid="S-B", gap_ms=250))

    # Start a gap-waiting request on S-A (seq 2 missing, send seq 3)
    task_a = asyncio.create_task(post(client, money("TRANSFER", 3, 1000, sid="S-A", minute=3)))
    await asyncio.sleep(0.02)

    # S-B processes 5 in-order events immediately without waiting for S-A's 250ms gap
    t0 = time.monotonic()
    for seq in range(2, 7):
        r = await post(client, money("TRANSFER", seq, 1000, sid="S-B", minute=seq))
        assert r.status_code == 200 and r.json()["decision"] == "APPROVE"
    sb_ms = (time.monotonic() - t0) * 1000
    assert sb_ms < 120  # S-B finished well before S-A's 250ms timeout!

    ra = await task_a
    assert ra.status_code == 200
    assert client._engine.registry.get("S-A").accounts["A-113"].available == 79000
    assert client._engine.registry.get("S-B").accounts["A-113"].available == 75000
