"""Compiled rule representation (Rule Language section 1.1 / 1.3).

Phase 3 uses this with hand-built ASTs only; the natural-language compiler that
produces it comes in a later phase.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Iterable, Union


@dataclass(frozen=True)
class Compare:
    fact: str
    op: str  # eq neq gt gte lt lte in not_in contains_any is_missing
    value: Any = None


@dataclass(frozen=True)
class All:
    children: tuple["Condition", ...]


@dataclass(frozen=True)
class Any_:
    children: tuple["Condition", ...]


@dataclass(frozen=True)
class Not:
    child: "Condition"


Condition = Union[Compare, All, Any_, Not]

SEVERITY = {"APPROVE": 0, "HOLD": 1, "DECLINE": 2}


@dataclass(frozen=True)
class Then:
    decision: str  # APPROVE | HOLD | DECLINE
    reason: str
    freeze: bool = False


@dataclass(frozen=True)
class CompiledRule:
    id: str
    priority: int
    when: Condition
    then: Then
    stop: bool
    enabled: bool = True


@dataclass(frozen=True)
class CompiledRuleset:
    version: str
    default_decision: str
    default_reason: str
    rules: tuple[CompiledRule, ...]  # enabled only, in evaluation order
    facts_read: tuple[str, ...]  # non-event.* facts read by enabled rules, first-seen order


def leaves(cond: Condition) -> Iterable[Compare]:
    if isinstance(cond, Compare):
        yield cond
    elif isinstance(cond, (All, Any_)):
        for c in cond.children:
            yield from leaves(c)
    elif isinstance(cond, Not):
        yield from leaves(cond.child)
    else:  # pragma: no cover
        raise TypeError(cond)


def build_ruleset(
    version: str, default_decision: str, default_reason: str, rules: Iterable[CompiledRule]
) -> CompiledRuleset:
    """Drop disabled rules, order by (priority, id code-point), collect facts read."""
    enabled = sorted((r for r in rules if r.enabled), key=lambda r: (r.priority, r.id))
    seen: dict[str, None] = {}
    for r in enabled:
        for leaf in leaves(r.when):
            if not leaf.fact.startswith("event."):
                seen.setdefault(leaf.fact, None)
    return CompiledRuleset(version, default_decision, default_reason, tuple(enabled), tuple(seen))


def empty_ruleset(version: str, default_decision: str, default_reason: str) -> CompiledRuleset:
    return CompiledRuleset(version, default_decision, default_reason, (), ())
