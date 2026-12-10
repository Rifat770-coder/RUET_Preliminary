"""Ledger atomicity, hold state machine, concurrency and property-based invariants."""
from __future__ import annotations

import asyncio
import copy
import threading
from concurrent.futures import ThreadPoolExecutor

import httpx
import json
import pytest
from hypothesis import HealthCheck, given, settings, strategies as st

from nightwatch.app import create_app
from nightwatch.bank.ledger import LedgerError, Plan, apply_plan, plan_capture, plan_release
from nightwatch.model.rules import Compare, Then
from nightwatch.validation.schema import validate_event

from kit import (
    boot, internal, money, new_engine, rule_json, ruleset_json, send, start_event,
)

BIG = Compare("event.amount", "gte", 20000)
MID = Compare("event.amount", "gte", 5000)
TABLE = {
    "hold": (MID, Then("HOLD", "ACCOUNT_TAKEOVER"), False),
    "decline-freeze": (BIG, Then("DECLINE", "MULE_ACTIVITY", True), True),
}
RULES = ruleset_json([rule_json("h", "hold", 20), rule_json("d", "decline-freeze", 10)])
ACCTS = [{"account_id": f"A-{i}", "customer_id": f"C-{i}", "balance": 30000} for i in range(1, 4)]


def snapshot(s):
    return (
        {k: (a.available, a.frozen) for k, a in s.accounts.items()},
        dict(s.capacity_used), s.external_in, s.external_out,
        {k: (r.decision, r.hold_state) for k, r in s.decisions.items()},
    )


def check_invariants(s, cap):
    assert all(a.available >= 0 for a in s.accounts.values()), "negative balance"
    # conservation: money is only created/destroyed at the declared external boundary
    assert s.total_available() + s.open_hold_total() == s.opening_total + s.external_in - s.external_out
    holds = [r for r in s.decisions.values() if r.hold_state is not None]
    assert all(r.decision == "HOLD" for r in holds)
    assert sum(s.capacity_used.values()) == sum(1 for r in s.decisions.values() if r.decision == "HOLD")
    assert all(0 < v <= cap for v in s.capacity_used.values())


# ---------------- apply_plan atomicity ----------------
def test_plan_is_all_or_nothing():
    e = new_engine(TABLE); s = boot(e, accounts=ACCTS)
    before = snapshot(s)
    with pytest.raises(LedgerError):  # second delta would overdraw; first must not apply
        apply_plan(s, Plan(deltas={"A-1": 100, "A-2": -30001}, capacity_bucket=("d", 1), freeze="A-1"))
    assert snapshot(s) == before
    with pytest.raises(LedgerError):
        apply_plan(s, Plan(deltas={"A-1": 100, "A-404": 5}))
    assert snapshot(s) == before
    with pytest.raises(LedgerError):
        apply_plan(s, Plan(deltas={"A-1": 100}, freeze="A-404"))
    assert snapshot(s) == before


def test_plan_refuses_duplicate_decision_record():
    e = new_engine(TABLE); s = boot(e, accounts=ACCTS, rules=RULES)
    send(e, money("TRANSFER", 2, 6000, account="A-1"))
    rec = s.decisions[2]
    before = snapshot(s)
    with pytest.raises(LedgerError):
        apply_plan(s, Plan(deltas={"A-1": -1}, record=copy.copy(rec)))
    assert snapshot(s) == before


# ---------------- hold state machine ----------------
def test_fraud_releases_exactly_once():
    e = new_engine(TABLE); s = boot(e, accounts=ACCTS, rules=RULES)
    send(e, money("TRANSFER", 2, 6000, account="A-1"))
    assert s.accounts["A-1"].available == 24000
    p = plan_release(s, 2); assert p is not None
    apply_plan(s, p)
    assert s.accounts["A-1"].available == 30000 and s.decisions[2].hold_state == "RELEASED"
    assert plan_release(s, 2) is None and plan_capture(s, 2) is None  # resolved: no more effect
    check_invariants(s, 5)


def test_legit_captures_exactly_once_external():
    e = new_engine(TABLE); s = boot(e, accounts=ACCTS, rules=RULES)
    send(e, money("TRANSFER", 2, 6000, account="A-1"))
    apply_plan(s, plan_capture(s, 2))
    assert s.accounts["A-1"].available == 24000 and s.external_out == 6000
    assert s.decisions[2].hold_state == "CAPTURED"
    assert plan_capture(s, 2) is None and plan_release(s, 2) is None
    check_invariants(s, 5)


def test_legit_on_internal_hold_credits_receiver_once():
    e = new_engine(TABLE); s = boot(e, accounts=ACCTS, rules=RULES)
    send(e, internal(2, 6000, sender="A-1", receiver="A-2"))
    assert s.accounts["A-2"].available == 30000
    apply_plan(s, plan_capture(s, 2))
    assert (s.accounts["A-1"].available, s.accounts["A-2"].available) == (24000, 36000)
    assert s.external_out == 0 and plan_capture(s, 2) is None
    check_invariants(s, 5)


def test_fraud_on_internal_hold_never_credits_receiver():
    e = new_engine(TABLE); s = boot(e, accounts=ACCTS, rules=RULES)
    send(e, internal(2, 6000, sender="A-1", receiver="A-2"))
    apply_plan(s, plan_release(s, 2))
    assert (s.accounts["A-1"].available, s.accounts["A-2"].available) == (30000, 30000)


def test_non_hold_records_have_no_hold_plans():
    e = new_engine(TABLE); s = boot(e, accounts=ACCTS, rules=RULES)
    send(e, money("TRANSFER", 2, 1000, account="A-1"))   # approve
    send(e, money("TRANSFER", 3, 25000, account="A-2"))  # decline
    for seq in (2, 3, 99):
        assert plan_release(s, seq) is None and plan_capture(s, seq) is None


def test_capacity_not_refunded_by_resolution():
    e = new_engine(TABLE); s = boot(e, accounts=ACCTS, rules=RULES, hold_cap=1)
    send(e, money("TRANSFER", 2, 6000, account="A-1"))
    apply_plan(s, plan_release(s, 2))
    _, b = send(e, money("TRANSFER", 3, 6000, account="A-1"))
    assert b["reason_codes"] == ["HOLD_CAPACITY_EXCEEDED"]


# ---------------- concurrency ----------------
def test_threads_same_account_never_overdraw():
    e = new_engine(); s = boot(e, accounts=[{"account_id": "A-1", "customer_id": "C", "balance": 50000}])
    events = [validate_event(money("TRANSFER", i, 1000, account="A-1", minute=i % 59)) for i in range(2, 202)]
    results = []
    barrier = threading.Barrier(16)

    def work(chunk):
        barrier.wait()
        return [json.loads(e.handle_sync(ev)[1]) for ev in chunk]

    chunks = [events[i::16] for i in range(16)]
    with ThreadPoolExecutor(16) as ex:
        for r in ex.map(work, chunks):
            results += r
    approved = [r for r in results if r["decision"] == "APPROVE"]
    declined = [r for r in results if r["decision"] == "DECLINE"]
    assert len(approved) == 50 and len(declined) == 150
    assert all(r["reason_codes"] == ["INSUFFICIENT_FUNDS"] for r in declined)
    assert s.accounts["A-1"].available == 0 and s.external_out == 50000
    # every balance_after is a distinct multiple: no two approvals saw the same balance
    assert sorted(r["balance_after"] for r in approved) == [i * 1000 for i in range(50)]
    check_invariants(s, 5)


def test_threads_duplicates_apply_once():
    e = new_engine(); s = boot(e, accounts=[{"account_id": "A-1", "customer_id": "C", "balance": 50000}])
    ev = validate_event(money("TRANSFER", 2, 7000, account="A-1"))
    barrier = threading.Barrier(24)

    def work(_):
        barrier.wait()
        return e.handle_sync(copy.deepcopy(ev))

    with ThreadPoolExecutor(24) as ex:
        out = list(ex.map(work, range(24)))
    assert len(set(out)) == 1 and s.accounts["A-1"].available == 43000


def test_threads_concurrent_session_start_creates_once():
    e = new_engine()
    ev = validate_event(start_event())
    barrier = threading.Barrier(16)

    def work(_):
        barrier.wait()
        return e.handle_sync(copy.deepcopy(ev))

    with ThreadPoolExecutor(16) as ex:
        out = list(ex.map(work, range(16)))
    assert len(set(out)) == 1 and len(e.registry) == 1


def test_threads_many_sessions_independent():
    e = new_engine()

    def night(i):
        sid = f"S-{i}"
        send(e, start_event(sid, accounts=[{"account_id": "A-1", "customer_id": "C", "balance": 10000}]))
        for k in range(2, 12):
            send(e, money("TRANSFER", k, 700, account="A-1", sid=sid))
        return e.registry.get(sid).accounts["A-1"].available

    with ThreadPoolExecutor(12) as ex:
        res = list(ex.map(night, range(40)))
    assert res == [10000 - 10 * 700] * 40


async def test_http_burst_same_account_never_overdraws():
    app = create_app(e := new_engine())
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://t") as c:
        await c.post("/decide", content=json.dumps(start_event(
            accounts=[{"account_id": "A-1", "customer_id": "C", "balance": 10000}])))
        rs = await asyncio.gather(*(
            c.post("/decide", content=json.dumps(money("TRANSFER", i, 1000, account="A-1", minute=i % 59)))
            for i in range(2, 32)))
    bodies = [r.json() for r in rs]
    assert sum(b["decision"] == "APPROVE" for b in bodies) == 10
    assert e.registry.get("S-1").accounts["A-1"].available == 0


# ---------------- property-based ----------------
op_strategy = st.lists(
    st.tuples(
        st.sampled_from(["SALARY_CREDIT", "REMITTANCE_IN", "TRANSFER", "MFS_CASHOUT", "CARD_TXN",
                         "BILL_PAY", "INTERNAL", "RELEASE", "CAPTURE", "DUP"]),
        st.integers(0, 2),     # account
        st.integers(1, 40000), # amount
        st.integers(0, 3),     # hour offset
        st.integers(0, 2),     # second account / pick
    ),
    min_size=1, max_size=60,
)


@settings(max_examples=300, deadline=None, suppress_health_check=[HealthCheck.too_slow])
@given(ops=op_strategy, cap=st.integers(0, 3))
def test_ledger_invariants_under_random_streams(ops, cap):
    e = new_engine(TABLE)
    s = boot(e, accounts=ACCTS, rules=RULES, hold_cap=cap)
    seq = 2
    history = []  # (event, response) for duplicate replays
    open_holds = []
    for kind, a, amount, hour, pick in ops:
        acct = f"A-{a + 1}"
        minute = seq % 59
        ts = f"2026-12-{10 + (hour // 2)}T{(20 + hour) % 24:02d}:{minute:02d}:00+06:00"
        if kind in ("RELEASE", "CAPTURE"):
            if not s.decisions:
                continue
            target = sorted(s.decisions)[pick % len(s.decisions)]
            p = (plan_release if kind == "RELEASE" else plan_capture)(s, target)
            was_open = s.decisions[target].hold_state == "OPEN"
            assert (p is not None) == was_open  # only an OPEN hold can ever be resolved
            if p:
                apply_plan(s, p)
                assert plan_release(s, target) is None and plan_capture(s, target) is None
        elif kind == "DUP":
            if not history:
                continue
            ev, first = history[pick % len(history)]
            before = snapshot(s)
            again = e.handle_sync(validate_event(copy.deepcopy(ev)))
            assert again == first and snapshot(s) == before  # no extra mutation, same bytes
        else:
            if kind == "INTERNAL":
                ev = internal(seq, amount, sender=acct, receiver=f"A-{(a + 1 + pick) % 3 + 1}")
                ev["ts"] = ev["received_at"] = ts
            else:
                ev = money(kind, seq, amount, account=acct)
                ev["ts"] = ev["received_at"] = ts
            frozen_before = s.accounts[acct].frozen
            avail_before = s.accounts[acct].available
            first = e.handle_sync(validate_event(copy.deepcopy(ev)))
            body = json.loads(first[1])
            history.append((ev, first))
            seq += 1
            if kind in ("SALARY_CREDIT", "REMITTANCE_IN"):
                assert body["decision"] == "APPROVE"  # frozen or not
                assert s.accounts[acct].available == avail_before + amount
            else:
                if frozen_before:
                    assert body["decision"] == "DECLINE" and body["reason_codes"] == ["ACCOUNT_FROZEN"]
                if body["decision"] == "APPROVE" and kind != "INTERNAL":
                    assert avail_before >= amount
            assert body["balance_after"] == s.accounts[acct].available
        check_invariants(s, cap)
    assert len(s.decisions) == len({r.seq for r in s.decisions.values()})
