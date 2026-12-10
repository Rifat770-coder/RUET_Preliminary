from __future__ import annotations

import copy
import json

import pytest

from nightwatch.errors import ApiError
from nightwatch.model.rules import All, Compare, Then
from nightwatch.validation.schema import validate_event

from kit import (
    StubCompiler, boot, internal, money, new_engine, rule_json, ruleset_json, rules_update, send,
    start_event, ts_at,
)

OUT_TYPES = ["TRANSFER", "MFS_CASHOUT", "CARD_TXN", "BILL_PAY"]

# opaque rule texts -> hand built ASTs
BIG = Compare("event.amount", "gte", 20000)
MID = Compare("event.amount", "gte", 5000)
TABLE = {
    "hold5k": (MID, Then("HOLD", "ACCOUNT_TAKEOVER"), False),
    "decline20k-freeze": (BIG, Then("DECLINE", "MULE_ACTIVITY", True), True),
    "decline20k": (BIG, Then("DECLINE", "MULE_ACTIVITY", False), True),
    "hold-with-freeze-flag": (MID, Then("HOLD", "CARD_TESTING", True), False),
    "always-hold": (All(()), Then("HOLD", "NONE"), False),
    "facts": (All((Compare("account.balance", "gte", 0), Compare("txn.hour", "gte", 0),
                   Compare("counterparty.is_new", "eq", True), Compare("f.never_defined", "gte", 1),
                   Compare("event.amount", "gte", 10**9))), Then("DECLINE", "NONE"), False),
}


def rs(*pairs, **kw):
    return ruleset_json([rule_json(i, t, p) for i, t, p in pairs], **kw)


def engine_with(rules=None, accounts=None, hold_cap=5):
    e = new_engine(TABLE)
    return e, boot(e, accounts=accounts, rules=rules, hold_cap=hold_cap)


# ---------------- money in ----------------
@pytest.mark.parametrize("t", ["SALARY_CREDIT", "REMITTANCE_IN"])
def test_money_in_credits(t):
    e, s = engine_with()
    st, b = send(e, money(t, 2, 5000))
    assert st == 200
    assert b["decision"] == "APPROVE" and b["reason_codes"] == ["NONE"] and b["matched_rules"] == []
    assert b["actions"] == [] and b["balance_after"] == 85000 and b["explanation"]
    assert "facts" not in b
    assert s.accounts["A-113"].available == 85000 and s.external_in == 5000


def test_money_in_runs_no_rules_even_with_decline_everything():
    e, s = engine_with(rs(("r", "always-hold", 1)))
    st, b = send(e, money("SALARY_CREDIT", 2, 100))
    assert b["decision"] == "APPROVE" and b["matched_rules"] == []


def test_money_in_credits_frozen_account():
    e, s = engine_with(rs(("r", "decline20k-freeze", 1)))
    _, b = send(e, money("TRANSFER", 2, 25000))
    assert b["actions"] == [{"type": "FREEZE", "account_id": "A-113"}] and s.accounts["A-113"].frozen
    st, b = send(e, money("REMITTANCE_IN", 3, 700))
    assert st == 200 and b["decision"] == "APPROVE" and b["balance_after"] == 80700


# ---------------- plain approve per type ----------------
@pytest.mark.parametrize("t", OUT_TYPES)
def test_money_out_approve_debits(t):
    e, s = engine_with()
    st, b = send(e, money(t, 2, 1234))
    assert st == 200 and b["decision"] == "APPROVE" and b["reason_codes"] == ["NONE"]
    assert b["balance_after"] == 78766 and s.accounts["A-113"].available == 78766
    assert b["matched_rules"] == [] and b["actions"] == [] and b["explanation"]
    assert b["facts"] == {}  # reached the engine; no rule reads anything
    assert s.external_out == 1234


def test_default_decision_applies_when_no_rule_matches():
    e, s = engine_with(ruleset_json(decision="DECLINE", reason="MULE_ACTIVITY"))
    _, b = send(e, money("TRANSFER", 2, 10))
    assert (b["decision"], b["reason_codes"], b["balance_after"]) == ("DECLINE", ["MULE_ACTIVITY"], 80000)
    e, s = engine_with(ruleset_json(decision="HOLD", reason="CARD_TESTING"))
    _, b = send(e, money("TRANSFER", 2, 10))
    assert (b["decision"], b["balance_after"]) == ("HOLD", 79990) and s.capacity_used


# ---------------- decline / hold ----------------
def test_rule_decline_changes_nothing():
    e, s = engine_with(rs(("r", "decline20k", 1)))
    _, b = send(e, money("TRANSFER", 2, 30000))
    assert b["decision"] == "DECLINE" and b["reason_codes"] == ["MULE_ACTIVITY"] and b["matched_rules"] == ["r"]
    assert b["actions"] == [] and b["balance_after"] == 80000
    assert s.total_available() == 80000 and s.external_out == 0 and not s.accounts["A-113"].frozen


def test_hold_reserves_once_and_lowers_available():
    e, s = engine_with(rs(("r", "hold5k", 1)))
    _, b = send(e, money("TRANSFER", 2, 15000))
    assert (b["decision"], b["reason_codes"], b["balance_after"]) == ("HOLD", ["ACCOUNT_TAKEOVER"], 65000)
    rec = s.decisions[2]
    assert rec.hold_state == "OPEN" and s.open_hold_total() == 15000 and s.external_out == 0
    assert sum(s.capacity_used.values()) == 1
    # later event sees the reduced available balance
    _, b2 = send(e, money("TRANSFER", 3, 65001))
    assert b2["reason_codes"] == ["INSUFFICIENT_FUNDS"]
    _, b3 = send(e, money("BILL_PAY", 4, 100))
    assert b3["balance_after"] == 64900


def test_hold_does_not_check_funds_twice_and_exact_balance_ok():
    e, s = engine_with()
    _, b = send(e, money("TRANSFER", 2, 80000))  # available == amount is allowed
    assert b["decision"] == "APPROVE" and b["balance_after"] == 0


# ---------------- insufficient funds / frozen ----------------
def test_insufficient_funds_shape_and_no_mutation():
    e, s = engine_with(rs(("r", "always-hold", 1)))
    st, b = send(e, money("TRANSFER", 2, 80001))
    assert st == 200
    assert b["decision"] == "DECLINE" and b["reason_codes"] == ["INSUFFICIENT_FUNDS"]
    assert b["matched_rules"] == [] and b["actions"] == [] and b["balance_after"] == 80000
    assert "facts" not in b or b["facts"] == {}
    assert s.total_available() == 80000 and not s.capacity_used  # rules never ran: no hold taken


def test_frozen_account_declines_before_funds_and_rules():
    e, s = engine_with(rs(("r", "decline20k-freeze", 1)))
    send(e, money("TRANSFER", 2, 25000))
    # frozen AND insufficient: frozen wins (step 2 before step 3)
    _, b = send(e, money("TRANSFER", 3, 10**9))
    assert b["reason_codes"] == ["ACCOUNT_FROZEN"] and b["matched_rules"] == [] and b["actions"] == []
    assert b["balance_after"] == 80000 and b["decision"] == "DECLINE"
    for i, t in enumerate(OUT_TYPES, start=4):
        _, b = send(e, money(t, i, 1))
        assert b["reason_codes"] == ["ACCOUNT_FROZEN"]
    assert s.accounts["A-113"].available == 80000


def test_freeze_requires_final_decline_and_freeze_flag():
    # freeze flag on a HOLD rule is ignored
    e, s = engine_with(rs(("r", "hold-with-freeze-flag", 1)))
    _, b = send(e, money("TRANSFER", 2, 6000))
    assert b["decision"] == "HOLD" and b["actions"] == [] and not s.accounts["A-113"].frozen
    # DECLINE rule without freeze
    e, s = engine_with(rs(("r", "decline20k", 1)))
    _, b = send(e, money("TRANSFER", 2, 25000))
    assert b["actions"] == [] and not s.accounts["A-113"].frozen
    # HOLD + DECLINE(freeze) both match: final DECLINE, freeze fires
    e, s = engine_with(rs(("h", "hold5k", 1), ("d", "decline20k-freeze", 2)))
    _, b = send(e, money("TRANSFER", 2, 25000))
    assert b["decision"] == "DECLINE" and b["matched_rules"] == ["h", "d"]
    assert b["actions"] == [{"type": "FREEZE", "account_id": "A-113"}]


def test_freeze_is_per_account_and_permanent():
    accts = [{"account_id": "A-1", "customer_id": "C-1", "balance": 50000},
             {"account_id": "A-2", "customer_id": "C-2", "balance": 50000}]
    e, s = engine_with(rs(("r", "decline20k-freeze", 1)), accounts=accts)
    send(e, money("TRANSFER", 2, 25000, account="A-1"))
    _, ok = send(e, money("TRANSFER", 3, 100, account="A-2"))
    assert ok["decision"] == "APPROVE"
    send(e, rules_update(4, ruleset_json()))  # new ruleset does not unfreeze
    _, b = send(e, money("TRANSFER", 5, 1, account="A-1"))
    assert b["reason_codes"] == ["ACCOUNT_FROZEN"]


# ---------------- hold capacity ----------------
def test_capacity_exceeded_becomes_approve_and_keeps_matched_rules():
    e, s = engine_with(rs(("r", "hold5k", 1)), hold_cap=2)
    ds = [send(e, money("TRANSFER", i, 6000, minute=10 + i))[1] for i in (2, 3, 4)]
    assert [d["decision"] for d in ds] == ["HOLD", "HOLD", "APPROVE"]
    assert ds[2]["reason_codes"] == ["HOLD_CAPACITY_EXCEEDED"] and ds[2]["matched_rules"] == ["r"]
    assert ds[2]["balance_after"] == 80000 - 3 * 6000
    assert s.decisions[4].hold_state is None and s.decisions[4].decision == "APPROVE"
    assert s.capacity_used == {("2026-12-10", 23): 2}
    assert s.external_out == 6000  # only the converted APPROVE left the bank


def test_converted_hold_does_not_consume_capacity_and_never_refunds():
    e, s = engine_with(rs(("r", "hold5k", 1)), hold_cap=1)
    send(e, money("TRANSFER", 2, 6000))
    for i in (3, 4, 5):
        send(e, money("TRANSFER", i, 6000))
    assert s.capacity_used == {("2026-12-10", 23): 1}


def test_capacity_is_per_dhaka_hour_bucket():
    e, s = engine_with(rs(("r", "hold5k", 1)), hold_cap=1)
    a = send(e, money("TRANSFER", 2, 6000, ts="2026-12-10T23:59:59+06:00"))[1]
    b = send(e, money("TRANSFER", 3, 6000, ts="2026-12-11T00:00:00+06:00"))[1]
    c = send(e, money("TRANSFER", 4, 6000, ts="2026-12-11T00:30:00+06:00"))[1]
    assert (a["decision"], b["decision"], c["decision"]) == ("HOLD", "HOLD", "APPROVE")
    assert set(s.capacity_used) == {("2026-12-10", 23), ("2026-12-11", 0)}


def test_zero_capacity_means_every_hold_is_approved():
    e, s = engine_with(rs(("r", "hold5k", 1)), hold_cap=0)
    _, b = send(e, money("TRANSFER", 2, 6000))
    assert b["decision"] == "APPROVE" and b["reason_codes"] == ["HOLD_CAPACITY_EXCEEDED"]


def test_declines_never_use_capacity():
    e, s = engine_with(rs(("r", "decline20k", 1)), hold_cap=1)
    send(e, money("TRANSFER", 2, 30000))
    assert not s.capacity_used


# ---------------- facts echo ----------------
def test_facts_are_exactly_those_read_by_enabled_rules():
    rules = ruleset_json([rule_json("f", "facts", 1), rule_json("off", "hold5k", 2, enabled=False)])
    e, s = engine_with(rules)
    _, b = send(e, money("TRANSFER", 2, 1000, minute=20))
    assert b["facts"] == {"account.balance": 80000, "txn.hour": 23, "counterparty.is_new": True,
                          "f.never_defined": None}
    assert "event.amount" not in b["facts"]
    assert b["decision"] == "APPROVE" and b["matched_rules"] == []


def test_non_transfer_counterparty_facts_are_null():
    rules = ruleset_json([rule_json("f", "facts", 1)])
    e, s = engine_with(rules)
    _, b = send(e, money("CARD_TXN", 2, 1000))
    assert b["facts"]["counterparty.is_new"] is None and b["facts"]["account.balance"] == 80000


# ---------------- INTERNAL ----------------
ACCTS2 = [{"account_id": "A-1", "customer_id": "C-1", "balance": 10000},
          {"account_id": "A-2", "customer_id": "C-2", "balance": 500}]


def test_internal_approve_moves_money_atomically():
    e, s = engine_with(accounts=ACCTS2)
    _, b = send(e, internal(2, 4000))
    assert b["decision"] == "APPROVE" and b["balance_after"] == 6000
    assert (s.accounts["A-1"].available, s.accounts["A-2"].available) == (6000, 4500)
    assert s.total_available() == 10500 and s.external_out == 0  # conserved, nothing left the bank


def test_internal_credit_goes_to_frozen_receiver():
    e, s = engine_with(rs(("r", "decline20k-freeze", 1)), accounts=[
        {"account_id": "A-1", "customer_id": "C-1", "balance": 50000},
        {"account_id": "A-2", "customer_id": "C-2", "balance": 500}])
    send(e, internal(2, 30000, sender="A-2", receiver="A-1"))  # declined (insufficient) -> no freeze
    s.accounts["A-2"].frozen = True  # simulate prior freeze
    _, b = send(e, internal(3, 1000, sender="A-1", receiver="A-2"))
    assert b["decision"] == "APPROVE" and s.accounts["A-2"].available == 1500


def test_internal_hold_reserves_sender_only():
    e, s = engine_with(rs(("r", "hold5k", 1)), accounts=ACCTS2)
    _, b = send(e, internal(2, 6000))
    assert b["decision"] == "HOLD" and b["balance_after"] == 4000
    assert (s.accounts["A-1"].available, s.accounts["A-2"].available) == (4000, 500)
    assert s.decisions[2].receiver == "A-2" and s.decisions[2].hold_state == "OPEN"


def test_internal_declined_changes_nothing():
    e, s = engine_with(rs(("r", "decline20k", 1)), accounts=ACCTS2)
    _, b = send(e, internal(2, 30000))  # insufficient funds first
    assert b["reason_codes"] == ["INSUFFICIENT_FUNDS"]
    assert (s.accounts["A-1"].available, s.accounts["A-2"].available) == (10000, 500)


def test_internal_to_self_is_neutral():
    e, s = engine_with(accounts=ACCTS2)
    _, b = send(e, internal(2, 3000, sender="A-1", receiver="A-1"))
    assert b["decision"] == "APPROVE" and b["balance_after"] == 10000 and s.accounts["A-1"].available == 10000


def test_internal_unknown_receiver_is_400_and_state_untouched():
    e, s = engine_with(accounts=ACCTS2)
    bad = internal(2, 100, receiver="A-404")
    with pytest.raises(ApiError) as ei:
        send(e, bad)
    assert (ei.value.status, ei.value.code) == (400, "UNKNOWN_ACCOUNT")
    assert s.total_available() == 10500 and 2 not in s.results


def test_external_rail_transfer_to_A_account_is_not_internal():
    e, s = engine_with(accounts=ACCTS2)
    t = money("TRANSFER", 2, 1000, account="A-1", rail="NPSB")
    t["counterparty"]["account_id"] = "A-2"
    send(e, t)
    assert s.accounts["A-2"].available == 500 and s.external_out == 1000  # no credit: rail not INTERNAL


# ---------------- idempotency & atomicity ----------------
def test_duplicate_money_event_applies_once():
    e, s = engine_with()
    ev = money("TRANSFER", 2, 1000)
    first = e.handle_sync(validate_event(copy.deepcopy(ev)))
    for _ in range(5):
        assert e.handle_sync(validate_event(copy.deepcopy(ev))) == first
    assert s.accounts["A-113"].available == 79000
    dup_late = copy.deepcopy(ev) | {"received_at": "2026-12-10T23:59:00+06:00"}
    assert e.handle_sync(validate_event(dup_late)) == first and s.accounts["A-113"].available == 79000


def test_same_seq_different_amount_is_mismatch_and_no_effect():
    e, s = engine_with()
    send(e, money("TRANSFER", 2, 1000))
    with pytest.raises(ApiError) as ei:
        send(e, money("TRANSFER", 2, 2000))
    assert ei.value.code == "PAYLOAD_MISMATCH" and s.accounts["A-113"].available == 79000


def test_duplicate_of_declined_event_does_not_reevaluate_after_rules_change():
    e, s = engine_with(rs(("r", "decline20k", 1)))
    ev = money("TRANSFER", 2, 25000)
    first = send(e, ev)
    send(e, rules_update(3, ruleset_json()))  # decline rule gone
    assert send(e, ev) == first and s.accounts["A-113"].available == 80000


def test_exception_mid_pipeline_leaves_no_trace(monkeypatch):
    e, s = engine_with(rs(("f", "facts", 1)))
    before = (s.total_available(), dict(s.capacity_used), len(s.decisions), s.external_out)

    def boom(name, ctx):
        raise RuntimeError("fact backend exploded")

    monkeypatch.setattr("nightwatch.bank.pipeline.resolve_fact", boom)
    with pytest.raises(RuntimeError):
        send(e, money("TRANSFER", 2, 1000))
    assert (s.total_available(), dict(s.capacity_used), len(s.decisions), s.external_out) == before
    assert 2 not in s.results
    monkeypatch.undo()
    _, b = send(e, money("TRANSFER", 2, 1000))  # same seq is still free and works
    assert b["balance_after"] == 79000


def test_failed_rules_update_keeps_previous_ruleset_and_consumes_seq():
    e, s = engine_with(rs(("r", "decline20k", 1)))
    bad = rules_update(2, ruleset_json([rule_json("x", "unknown text", 1)]))
    st, b = send(e, bad)
    assert (st, b) == (422, {"error": "COMPILATION_FAILED"})
    assert send(e, bad) == (422, {"error": "COMPILATION_FAILED"})  # duplicate -> same 422
    _, d = send(e, money("TRANSFER", 3, 25000))
    assert d["decision"] == "DECLINE"  # old ruleset still live


def test_failed_session_start_keeps_night_with_default_only():
    e = new_engine(TABLE)
    bad_rules = ruleset_json([rule_json("x", "unknown text", 1)], decision="HOLD", reason="CARD_TESTING")
    st, b = send(e, start_event(rules=bad_rules))
    assert (st, b) == (422, {"error": "COMPILATION_FAILED"})
    s = e.registry.get("S-1")
    assert s is not None and "A-113" in s.accounts
    _, d = send(e, money("TRANSFER", 2, 100))
    assert d["decision"] == "HOLD" and d["reason_codes"] == ["CARD_TESTING"] and d["matched_rules"] == []
    assert send(e, start_event(rules=bad_rules)) == (422, {"error": "COMPILATION_FAILED"})


def test_response_json_is_exactly_what_is_stored():
    e, s = engine_with()
    st, body = e.handle_sync(validate_event(money("TRANSFER", 2, 100)))
    assert s.results[2].body is body and json.loads(body)["balance_after"] == 79900
