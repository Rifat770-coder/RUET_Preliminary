"""Pure rule evaluation with the strict type / missing-fact semantics of Rule Language 1.3-1.4."""
from __future__ import annotations

import unicodedata
from dataclasses import dataclass
from typing import Any, Callable

from ..model.rules import (
    SEVERITY, All, Any_, Compare, CompiledRule, CompiledRuleset, Condition, Not,
)

FactGetter = Callable[[str], Any]  # returns None when the fact is missing / null


def _is_int(x: Any) -> bool:
    return type(x) is int  # bool is NOT a number


def eval_compare(c: Compare, get: FactGetter) -> bool:
    fact = get(c.fact)
    op = c.op
    if op == "is_missing":
        return fact is None
    if fact is None:
        return False  # missing / null: every other operator is false (even neq, not_in)
    v = c.value
    if op == "eq":
        return type(fact) is type(v) and fact == v
    if op == "neq":
        return type(fact) is type(v) and fact != v
    if op in ("gt", "gte", "lt", "lte"):
        if not (_is_int(fact) and _is_int(v)):
            return False
        return {"gt": fact > v, "gte": fact >= v, "lt": fact < v, "lte": fact <= v}[op]
    if op in ("in", "not_in"):
        if not isinstance(v, (list, tuple)):
            return False
        hit = any(type(e) is type(fact) and e == fact for e in v)
        return hit if op == "in" else not hit
    if op == "contains_any":
        if type(fact) is not str or not isinstance(v, (list, tuple)):
            return False
        hay = unicodedata.normalize("NFC", fact).lower()
        for e in v:
            if type(e) is str and unicodedata.normalize("NFC", e).lower() in hay:
                return True
        return False
    return False  # unknown operator can never match; nothing raises


def evaluate(cond: Condition, get: FactGetter) -> bool:
    if isinstance(cond, Compare):
        return eval_compare(cond, get)
    if isinstance(cond, All):
        return all(evaluate(c, get) for c in cond.children)  # empty -> True
    if isinstance(cond, Any_):
        return any(evaluate(c, get) for c in cond.children)  # empty -> False
    if isinstance(cond, Not):
        return not evaluate(cond.child, get)
    raise TypeError(cond)


@dataclass(frozen=True)
class RuleOutcome:
    decision: str
    reasons: tuple[str, ...]
    matched: tuple[str, ...]
    freeze: bool  # some matched DECLINE rule has freeze=true (step 6 also needs final DECLINE)


def aggregate(ruleset: CompiledRuleset, matched: list[CompiledRule]) -> RuleOutcome:
    """Design decision D1 (the spec does not define multi-match combination).

    Strictest decision wins (DECLINE > HOLD > APPROVE). Reasons come from matched rules
    that carry the winning decision, evaluation order, de-duplicated; NONE is dropped when
    a real reason is present. No match -> the ruleset default.
    """
    if not matched:
        return RuleOutcome(ruleset.default_decision, (ruleset.default_reason,), (), False)
    final = max((r.then.decision for r in matched), key=SEVERITY.__getitem__)
    reasons: list[str] = []
    for r in matched:
        if r.then.decision == final and r.then.reason not in reasons:
            reasons.append(r.then.reason)
    real = [x for x in reasons if x != "NONE"]
    reasons = real or ["NONE"]
    freeze = any(r.then.decision == "DECLINE" and r.then.freeze for r in matched)
    return RuleOutcome(final, tuple(reasons), tuple(r.id for r in matched), freeze)


def evaluate_ruleset(ruleset: CompiledRuleset, get: FactGetter) -> RuleOutcome:
    matched: list[CompiledRule] = []
    for rule in ruleset.rules:
        if evaluate(rule.when, get):
            matched.append(rule)
            if rule.stop:
                break
    return aggregate(ruleset, matched)
