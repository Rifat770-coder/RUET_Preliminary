from __future__ import annotations

import pytest

from nightwatch.model.rules import All, Any_, Compare, CompiledRule, Not, Then, build_ruleset
from nightwatch.rules.evaluator import aggregate, evaluate, evaluate_ruleset


def ev(cond, facts):
    return evaluate(cond, lambda n: facts.get(n))


def C(fact, op, value=None):
    return Compare(fact, op, value)


# ---- strict types ----
def test_bool_is_not_a_number():
    f = {"counterparty.is_new": True, "n": 1}
    assert not ev(C("counterparty.is_new", "eq", 1), f)  # the spec's own example
    assert not ev(C("counterparty.is_new", "gte", 1), f)
    assert not ev(C("n", "eq", True), f)
    assert not ev(C("n", "gt", True), f)
    assert ev(C("counterparty.is_new", "eq", True), f)
    assert ev(C("n", "eq", 1), f)


def test_string_vs_int_strict():
    f = {"s": "7000", "n": 7000}
    assert not ev(C("s", "eq", 7000), f) and not ev(C("n", "eq", "7000"), f)
    assert ev(C("s", "eq", "7000"), f) and ev(C("n", "eq", 7000), f)
    assert not ev(C("s", "gt", 1), f)  # fact must be a number


def test_eq_is_case_sensitive_no_trim():
    assert not ev(C("s", "eq", "cash"), {"s": "Cash"})
    assert not ev(C("s", "eq", "Cash"), {"s": "Cash "})


def test_big_ints():
    big = 2**70
    assert ev(C("n", "gt", 2**40), {"n": big}) and ev(C("n", "eq", big), {"n": big})


@pytest.mark.parametrize("op,v,exp", [("gt", 5, False), ("gte", 5, True), ("lt", 5, False), ("lte", 5, True),
                                       ("gt", 4, True), ("lt", 6, True)])
def test_numeric_boundaries(op, v, exp):
    assert ev(C("n", op, v), {"n": 5}) is exp


# ---- missing / null ----
@pytest.mark.parametrize("op,v", [("eq", 1), ("neq", 1), ("gt", 1), ("gte", 1), ("lt", 1), ("lte", 1),
                                   ("in", [1]), ("not_in", [1]), ("not_in", []), ("contains_any", ["a"])])
def test_missing_makes_every_op_false_except_is_missing(op, v):
    assert not ev(C("x", op, v), {})
    assert not ev(C("x", op, v), {"x": None})
    assert ev(C("x", "is_missing"), {}) and ev(C("x", "is_missing"), {"x": None})
    assert not ev(C("x", "is_missing"), {"x": ""})  # empty string is present


def test_not_flips_missing_leaf_to_true():
    assert ev(Not(C("x", "neq", 1)), {})
    assert ev(Not(C("x", "not_in", [1])), {})


def test_neq_type_mismatch_is_false():
    assert not ev(C("n", "neq", "5"), {"n": 5})
    assert ev(C("n", "neq", 6), {"n": 5})


# ---- lists ----
def test_in_not_in():
    assert ev(C("n", "in", [1, 5]), {"n": 5}) and not ev(C("n", "in", [1, 2]), {"n": 5})
    assert not ev(C("n", "in", []), {"n": 5}) and ev(C("n", "not_in", []), {"n": 5})
    assert not ev(C("n", "in", [True]), {"n": 1})  # different type never equals
    assert ev(C("n", "not_in", ["5"]), {"n": 5})
    assert ev(C("s", "not_in", ["BD"]), {"s": "US"}) and not ev(C("s", "not_in", ["BD"]), {"s": "BD"})


def test_contains_any():
    f = {"m": "Invest BONUS now"}
    assert ev(C("m", "contains_any", ["bonus"]), f)
    assert not ev(C("m", "contains_any", ["loan"]), f)
    assert not ev(C("m", "contains_any", []), f)
    assert ev(C("m", "contains_any", [""]), f) and ev(C("m", "contains_any", [""]), {"m": ""})
    assert not ev(C("n", "contains_any", ["1"]), {"n": 1})  # non-string fact
    # NFC: 'e' + combining acute == precomposed 'é'
    assert ev(C("m", "contains_any", ["caf\u00e9"]), {"m": "CAFE\u0301"})


# ---- groups ----
def test_empty_groups():
    assert ev(All(()), {}) and not ev(Any_(()), {})
    assert not ev(Not(All(())), {}) and ev(Not(Any_(())), {})


def test_nested():
    c = All((C("a", "gte", 1), Any_((C("b", "eq", "x"), Not(C("c", "eq", True))))))
    assert ev(c, {"a": 1, "b": "y", "c": False})
    assert not ev(c, {"a": 1, "b": "y", "c": True})


# ---- ruleset evaluation ----
def R(i, p, when, dec, reason="NONE", freeze=False, stop=False, enabled=True):
    return CompiledRule(i, p, when, Then(dec, reason, freeze), stop, enabled)


TRUE = All(())
FALSE = Any_(())


def run(rules, facts=None, default=("APPROVE", "NONE")):
    rs = build_ruleset("v", default[0], default[1], rules)
    return evaluate_ruleset(rs, lambda n: (facts or {}).get(n))


def test_default_when_nothing_matches():
    o = run([R("a", 1, FALSE, "DECLINE")], default=("HOLD", "MULE_ACTIVITY"))
    assert (o.decision, o.reasons, o.matched) == ("HOLD", ("MULE_ACTIVITY",), ())


def test_priority_then_codepoint_id_order_and_matched_order():
    o = run([R("b", 5, TRUE, "HOLD", "MULE_ACTIVITY"), R("a", 5, TRUE, "HOLD", "CARD_TESTING"),
             R("Z", 5, TRUE, "HOLD", "ACCOUNT_TAKEOVER"), R("first", 1, TRUE, "HOLD", "DORMANT_REACTIVATION")])
    assert o.matched == ("first", "Z", "a", "b")  # 'Z' (0x5a) sorts before 'a' (0x61)
    assert o.reasons == ("DORMANT_REACTIVATION", "ACCOUNT_TAKEOVER", "CARD_TESTING", "MULE_ACTIVITY")


def test_stop_only_when_matching():
    o = run([R("a", 1, FALSE, "DECLINE", stop=True), R("b", 2, TRUE, "HOLD", "CARD_TESTING")])
    assert o.matched == ("b",)
    o = run([R("a", 1, TRUE, "HOLD", "CARD_TESTING", stop=True), R("b", 2, TRUE, "DECLINE", "MULE_ACTIVITY")])
    assert o.matched == ("a",) and o.decision == "HOLD"


def test_disabled_rules_skipped():
    o = run([R("a", 1, TRUE, "DECLINE", enabled=False)])
    assert o.matched == () and o.decision == "APPROVE"


def test_strictest_decision_wins_and_reasons_follow_winner():
    o = run([R("a", 1, TRUE, "HOLD", "CARD_TESTING"), R("b", 2, TRUE, "DECLINE", "MULE_ACTIVITY"),
             R("c", 3, TRUE, "APPROVE", "NONE")])
    assert (o.decision, o.reasons, o.matched) == ("DECLINE", ("MULE_ACTIVITY",), ("a", "b", "c"))


def test_none_dropped_when_real_reason_present_and_dedup():
    o = run([R("a", 1, TRUE, "HOLD", "NONE"), R("b", 2, TRUE, "HOLD", "MULE_ACTIVITY"),
             R("c", 3, TRUE, "HOLD", "MULE_ACTIVITY")])
    assert o.reasons == ("MULE_ACTIVITY",)
    assert run([R("a", 1, TRUE, "HOLD", "NONE")]).reasons == ("NONE",)


def test_freeze_flag_only_from_decline_rules():
    assert run([R("a", 1, TRUE, "HOLD", freeze=True)]).freeze is False
    assert run([R("a", 1, TRUE, "DECLINE", freeze=True)]).freeze is True
    assert run([R("a", 1, TRUE, "DECLINE", freeze=False), R("b", 2, TRUE, "HOLD", freeze=True)]).freeze is False


def test_facts_read_excludes_event_fields_disabled_rules_and_includes_after_stop():
    rs = build_ruleset("v", "APPROVE", "NONE", [
        R("a", 1, All((C("event.amount", "gte", 1), C("f.x", "gte", 1), C("account.balance", "lt", 5))), "HOLD", stop=True),
        R("b", 2, C("f.y", "eq", 1), "HOLD"),  # after a stop rule: still read
        R("c", 3, C("f.hidden", "eq", 1), "HOLD", enabled=False),
        R("d", 4, C("f.x", "gte", 2), "HOLD"),
    ])
    assert rs.facts_read == ("f.x", "account.balance", "f.y")
