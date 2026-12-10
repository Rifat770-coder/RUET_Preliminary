"""Tests for the deterministic English rule compiler (Phase 5)."""
from __future__ import annotations

import json
import pytest

from nightwatch.engine import Engine
from nightwatch.errors import CompilationError
from nightwatch.model.events import RuleSpec, Ruleset, RulesetDefault
from nightwatch.model.rules import All, Any_, Compare, Not, Then
from nightwatch.rules.compiler import RuleCompiler, ast_canonical_hash, compile_rule_spec
from nightwatch.rules.evaluator import evaluate
from nightwatch.validation.schema import validate_event


def make_rule(text: str, rid: str = "R-1", priority: int = 10, enabled: bool = True) -> RuleSpec:
    return RuleSpec(id=rid, priority=priority, enabled=enabled, text=text)


def make_ruleset(texts: list[tuple[str, int, str]], version: str = "R-1") -> Ruleset:
    return Ruleset(
        version=version,
        default=RulesetDefault(decision="APPROVE", reason="NONE"),
        rules=[make_rule(t, rid, prio) for rid, prio, t in texts],
    )


# ==============================================================================
# 1. Exact Night 0 rules (verified against Rule Language section 1.7 page 8)
# ==============================================================================
def test_night0_r1_and_r2_compile_to_exact_spec_ast(night0):
    r1_json = night0["deliveries"][0]["event"]["config"]["rules"]
    r2_json = night0["deliveries"][4]["event"]["rules"]

    compiler = RuleCompiler()
    rs1 = compiler.compile(Ruleset.model_validate(r1_json))
    rs2 = compiler.compile(Ruleset.model_validate(r2_json))

    expected_ato_02_when = All((
        Compare("f.mins_since_sim_swap", "lte", 60),
        Compare("counterparty.is_new", "eq", True),
        Any_((
            Compare("event.amount", "gte", 50000),
            Compare("f.out_count_10m", "gte", 1),
        )),
    ))
    expected_ato_03_when = All((
        Compare("f.failed_logins_45m", "gte", 2),
        Compare("f.mins_since_sim_swap", "lte", 60),
    ))

    # R-1 has R-ATO-02
    assert len(rs1.rules) == 1
    assert rs1.rules[0].id == "R-ATO-02"
    assert rs1.rules[0].when == expected_ato_02_when
    assert rs1.rules[0].then == Then("DECLINE", "ACCOUNT_TAKEOVER", freeze=True)
    assert rs1.rules[0].stop is True

    # R-2 rewords R-ATO-02 (outcome-first) -> MUST compile to the EXACT same AST!
    assert len(rs2.rules) == 2
    assert rs2.rules[0].id == "R-ATO-02"
    assert rs2.rules[0].when == expected_ato_02_when
    assert rs2.rules[0].then == Then("DECLINE", "ACCOUNT_TAKEOVER", freeze=True)
    assert rs2.rules[0].stop is True

    # R-2 also adds R-ATO-03
    assert rs2.rules[1].id == "R-ATO-03"
    assert rs2.rules[1].when == expected_ato_03_when
    assert rs2.rules[1].then == Then("HOLD", "ACCOUNT_TAKEOVER", freeze=False)
    assert rs2.rules[1].stop is False

    # Facts read by R-2 (excludes event.amount)
    assert set(rs2.facts_read) == {
        "f.mins_since_sim_swap",
        "counterparty.is_new",
        "f.out_count_10m",
        "f.failed_logins_45m",
    }


def test_night0_full_replay_in_seq_order_with_real_compiler(night0):
    engine = Engine()  # uses real RuleCompiler!
    for d in sorted(night0["deliveries"], key=lambda x: x["event"]["seq"]):
        st, raw = engine.handle_sync(validate_event(d["event"]))
        body = json.loads(raw)
        assert st == d["status"], f"seq {d['event']['seq']}"
        for key in ("decision", "reason_codes", "matched_rules", "actions", "balance_after", "facts"):
            if key in d["body"]:
                assert body[key] == d["body"][key], f"seq {d['event']['seq']} field {key}"


# ==============================================================================
# 2. Operators, boundaries, strict types, enums, lists, Bangla/Unicode
# ==============================================================================
@pytest.mark.parametrize("phrase,op,val", [
    ("the amount is 50000 Taka or more", "gte", 50000),
    ("the amount is at least 50000 Taka", "gte", 50000),
    ("the amount is 50000 or less", "lte", 50000),
    ("the amount is no more than 50000 Taka", "lte", 50000),
    ("the amount is more than 50000 Taka", "gt", 50000),
    ("the amount is less than 50000 Taka", "lt", 50000),
    ("the amount is not equal to 50000", "neq", 50000),
    ("the amount is something other than 50000", "neq", 50000),
    ("the amount equals -5", "eq", -5),
])
def test_boundary_and_equality_operators(phrase, op, val):
    r = compile_rule_spec(make_rule(
        f"If {phrase}, then hold it for the analysts as mule activity, and keep checking the rest."
    ))
    assert r.when == Compare("event.amount", op, val)
    assert r.then == Then("HOLD", "MULE_ACTIVITY", False)
    assert r.stop is False


def test_strict_typed_values_from_spec():
    # RL 1.4 & 1.7 example: "whether the payee is new equals the number 1"
    r1 = compile_rule_spec(make_rule(
        "If whether the payee is new equals the number 1, then decline it as mule activity, and don't check any further rules."
    ))
    assert r1.when == Compare("counterparty.is_new", "eq", 1)
    assert type(r1.when.value) is int
    assert not evaluate(r1.when, lambda f: True)

    r2 = compile_rule_spec(make_rule(
        'If the amount equals the string "7000", then approve it with no fraud reason, and keep checking the rest.'
    ))
    assert r2.when == Compare("event.amount", "eq", "7000")
    assert type(r2.when.value) is str


def test_lists_and_contains_any_with_bangla_and_empty():
    r_in = compile_rule_spec(make_rule(
        'If the merchant\'s country is none of these: "BD", then hold it for the analysts as card testing, and keep checking the rest.'
    ))
    assert r_in.when == Compare("event.merchant.country", "not_in", ("BD",))

    r_multi = compile_rule_spec(make_rule(
        'If the merchant\'s category is one of these: "CRYPTO", "GAMBLING", "WIRE", then decline it as card testing, and don\'t check any further rules.'
    ))
    assert r_multi.when == Compare("event.merchant.category", "in", ("CRYPTO", "GAMBLING", "WIRE"))

    r_contains = compile_rule_spec(make_rule(
        'If the memo contains any of these, ignoring case: "Cash", "বিকাশ urgent", then hold it for the analysts as a social engineering scam, and keep checking the rest.'
    ))
    assert r_contains.when == Compare("event.memo", "contains_any", ("Cash", "বিকাশ urgent"))

    r_empty_list = compile_rule_spec(make_rule(
        "If the merchant's country is one of an empty list of values, which is never true, then decline it as card testing, and keep checking the rest."
    ))
    assert r_empty_list.when == Compare("event.merchant.country", "in", ())


def test_is_missing_and_not():
    r_miss = compile_rule_spec(make_rule(
        "If the memo is missing or null, then approve it with no fraud reason, and keep checking the rest."
    ))
    assert r_miss.when == Compare("event.memo", "is_missing", None)

    r_not = compile_rule_spec(make_rule(
        "If it is not the case that both the amount is at least 10000 Taka and the customer is elderly, then approve it with no fraud reason, and don't check any further rules."
    ))
    assert r_not.when == Not(All((
        Compare("event.amount", "gte", 10000),
        Compare("event.customer.segment", "eq", "ELDERLY"),
    )))


def test_published_enum_wording():
    r = compile_rule_spec(make_rule(
        "Decline it as a social engineering scam when all of these: it is sent by RTGS, the customer is aged 60 or more, and the customer is an elderly customer. Once that matches, don't check any further rules."
    ))
    assert r.when == All((
        Compare("event.rail", "eq", "RTGS"),
        Compare("event.customer.age_band", "eq", "60+"),
        Compare("event.customer.segment", "eq", "ELDERLY"),
    ))
    assert r.then == Then("DECLINE", "SOCIAL_ENGINEERING_SCAM", False)
    assert r.stop is True


def test_empty_groups():
    r_all = compile_rule_spec(make_rule(
        "If all of an empty list of conditions are met, which is always true, then approve it with no fraud reason, and keep checking the rest."
    ))
    assert r_all.when == All(())

    r_any = compile_rule_spec(make_rule(
        "If any one of an empty list of conditions is met, which is never true, then decline it as a dormant reactivation, and don't check any further rules."
    ))
    assert r_any.when == Any_(())


# ==============================================================================
# 3. Feature disambiguation (including include-current pairs & unknown facts)
# ==============================================================================
@pytest.mark.parametrize("clause,expected_fact,op,val", [
    ("the number of different sending accounts among earlier transfers to the same payee account in the 60 minutes before this event is 3 or more",
     "f.payers_60m", "gte", 3),
    ("the number of different sending accounts among earlier transfers to the same payee account in the 60 minutes before this event, including this one, is 3 or more",
     "f.senders_to_cp_60m", "gte", 3),
    ("the sum of amounts over earlier outgoing payments (transfers, MFS cash-outs, card payments or bill payments) from the same account in the 30 minutes before this event is at least 20000 Taka",
     "f.out_sum_30m", "gte", 20000),
    ("the sum of amounts over earlier outgoing payments (transfers, MFS cash-outs, card payments or bill payments) from the same account in the 30 minutes before this event, including this one, is at least 20000 Taka",
     "f.out_sum_30m_inc", "gte", 20000),
    ("the number of earlier card payments of the same card whose amount is at most 100 in the 10 minutes before this event is 3 or more",
     "f.small_card_10m", "gte", 3),
    ("the largest amount among earlier card payments of the same card in the 120 minutes before this event, including this one, is more than 10000 Taka",
     "f.card_max_120m", "gt", 10000),
    ("the largest amount among earlier card payments of the same card in the 30 minutes before this event is more than 10000 Taka",
     "f.card_max_30m", "gt", 10000),
    ("the number of earlier transfers or MFS cash-outs of the same device whose amount is at least 10000 in the 60 minutes before this event is 2 or more",
     "f.dev_big_60m", "gte", 2),
    ("the number of different agents among earlier MFS cash-outs of the same account in the 90 minutes before this event, including this one, is 3 or more",
     "f.agents_90m", "gte", 3),
    ("the full minutes since this customer last added this payee as a beneficiary is 15 minutes or less",
     "counterparty.mins_since_beneficiary_add", "lte", 15),
    ("the customer's available balance just before this event is less than 5000 Taka",
     "account.balance", "lt", 5000),
    ("the hour in Dhaka is 23 or more",
     "txn.hour", "gte", 23),
])
def test_feature_and_builtin_resolution(clause, expected_fact, op, val):
    r = compile_rule_spec(make_rule(
        f"If {clause}, then hold it for the analysts as mule activity, and keep checking the rest."
    ))
    assert r.when == Compare(expected_fact, op, val)


def test_unknown_fact_compiles_without_422_and_is_omitted_from_facts_read():
    compiler = RuleCompiler()
    rs = make_ruleset([
        ("R-UNK", 10, "If the customer's risk score is more than 80, then decline it as mule activity, and keep checking the rest."),
        ("R-BADWIN", 20, "If the number of outgoing payments (transfers, MFS cash-outs, card payments or bill payments) from the same account in the 5 minutes before this event is 2 or more, then hold it for the analysts as mule activity, and keep checking the rest."),
    ])
    compiled = compiler.compile(rs)
    assert len(compiled.rules) == 2
    assert compiled.rules[0].when.fact.startswith("__unknown__:")
    assert compiled.rules[1].when.fact.startswith("__unknown__:")
    assert compiled.facts_read == ()  # unknown facts omitted from facts_read


# ==============================================================================
# 4. Compilation errors, caching, and canonical AST hash
# ==============================================================================
@pytest.mark.parametrize("bad_text", [
    "",
    "Just some random text without outcome",
    'If the amount is 50000 or more, then decline it as an account takeover and "unclosed quote',
    "If the amount is 50000 or more, then hold it for the analysts as mule activity, freeze the account, and keep checking the rest.",  # freeze on HOLD
    "If the amount is 50000 or more, then decline it as mule activity.",  # missing stop clause
    "If the amount is 50000 or more, then decline it, and don't check any further rules.",  # missing reason
])
def test_compilation_errors_are_deterministic(bad_text):
    with pytest.raises(CompilationError):
        compile_rule_spec(make_rule(bad_text))


def test_disabled_unparseable_rule_is_skipped():
    compiler = RuleCompiler()
    rs = Ruleset(
        version="R-1",
        default=RulesetDefault(decision="APPROVE", reason="NONE"),
        rules=[make_rule("this is not valid english", enabled=False)],
    )
    compiled = compiler.compile(rs)
    assert compiled.rules == ()


def test_compiler_cache_and_canonical_hash_equivalence():
    compiler = RuleCompiler()
    rs_a = make_ruleset([
        ("R-1", 10, "If the amount is 50000 Taka or more, then decline it as mule activity, and don't check any further rules."),
    ])
    rs_b = make_ruleset([
        ("R-1", 10, "Decline it as mule activity when the amount is at least 50000 Taka. Once that matches, don't check any further rules."),
    ])
    c1 = compiler.compile(rs_a)
    c2 = compiler.compile(rs_a)
    c3 = compiler.compile(rs_b)
    assert c1 is c2
    assert compiler.cache_hits == 1 and compiler.cache_misses == 2
    assert ast_canonical_hash(c1) == ast_canonical_hash(c3)
