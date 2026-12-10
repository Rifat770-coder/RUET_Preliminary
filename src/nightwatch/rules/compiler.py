"""Stages 5-7: Deterministic English Rule Compiler, AST validator, canonical hash, and cache."""
from __future__ import annotations

import hashlib
import json
import threading
from dataclasses import dataclass
from typing import Any

from ..errors import CompilationError
from ..model.events import RuleSpec, Ruleset
from ..model.rules import (
    All, Any_, Compare, CompiledRule, CompiledRuleset, Condition, Not, build_ruleset, leaves,
)
from .condition import parse_condition
from .normalize import normalize_and_mask
from .outcome import extract_outcome
from .resolver import is_known_fact

VALID_OPS = frozenset({"eq", "neq", "gt", "gte", "lt", "lte", "in", "not_in", "contains_any", "is_missing"})
MAX_NESTING = 5


def _condition_to_dict(c: Condition) -> dict[str, Any]:
    if isinstance(c, Compare):
        val = list(c.value) if isinstance(c.value, tuple) else c.value
        return {"fact": c.fact, "op": c.op, "value": val}
    if isinstance(c, All):
        return {"all": [_condition_to_dict(ch) for ch in c.children]}
    if isinstance(c, Any_):
        return {"any": [_condition_to_dict(ch) for ch in c.children]}
    if isinstance(c, Not):
        return {"not": _condition_to_dict(c.child)}
    raise TypeError(c)


def compiled_rule_to_dict(r: CompiledRule) -> dict[str, Any]:
    then: dict[str, Any] = {"decision": r.then.decision, "reason": r.then.reason}
    if r.then.freeze:
        then["freeze"] = True
    return {"id": r.id, "priority": r.priority, "when": _condition_to_dict(r.when), "then": then, "stop": r.stop}


def ast_canonical_hash(rs: CompiledRuleset) -> str:
    payload = {
        "version": rs.version,
        "default": {"decision": rs.default_decision, "reason": rs.default_reason},
        "rules": [compiled_rule_to_dict(r) for r in rs.rules],
    }
    raw = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def _validate_condition(c: Condition, depth: int = 0) -> None:
    if depth > MAX_NESTING:
        raise CompilationError(f"nesting depth {depth} exceeds {MAX_NESTING}")
    if isinstance(c, Compare):
        if c.op not in VALID_OPS:
            raise CompilationError(f"invalid operator {c.op}")
        if c.op in ("gt", "gte", "lt", "lte") and type(c.value) is not int:
            raise CompilationError(f"operator {c.op} requires int value, got {c.value!r}")
        if c.op in ("in", "not_in", "contains_any") and not isinstance(c.value, (list, tuple)):
            raise CompilationError(f"operator {c.op} requires array value")
        return
    if isinstance(c, (All, Any_)):
        for ch in c.children:
            _validate_condition(ch, depth + 1)
        return
    if isinstance(c, Not):
        _validate_condition(c.child, depth + 1)
        return
    raise CompilationError(f"unknown condition node {c!r}")


def compile_rule_spec(spec: RuleSpec) -> CompiledRule:
    """Compile one RuleSpec from English text into a validated CompiledRule."""
    norm = normalize_and_mask(spec.text)
    split = extract_outcome(norm.text)
    when = parse_condition(split.condition_text, norm)
    _validate_condition(when, depth=0)
    return CompiledRule(
        id=spec.id,
        priority=spec.priority,
        when=when,
        then=split.then,
        stop=split.stop,
        enabled=spec.enabled,
    )


def _ruleset_cache_key(rs: Ruleset) -> str:
    obj = {
        "version": rs.version,
        "default": {"decision": rs.default.decision, "reason": rs.default.reason},
        "rules": [
            {"id": r.id, "priority": r.priority, "enabled": r.enabled, "text": r.text}
            for r in rs.rules
        ],
    }
    raw = json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


@dataclass(frozen=True)
class CompilationInspection:
    compiled: CompiledRule
    ast_dict: dict[str, Any]
    facts_read: tuple[str, ...]
    unknown_facts: tuple[str, ...]


class RuleCompiler:
    """Deterministic, cached English-to-AST ruleset compiler."""

    def __init__(self) -> None:
        self._cache: dict[str, CompiledRuleset] = {}
        self._lock = threading.Lock()
        self.cache_hits = 0
        self.cache_misses = 0

    def __call__(self, rs: Ruleset) -> CompiledRuleset:
        return self.compile(rs)

    def compile(self, rs: Ruleset) -> CompiledRuleset:
        key = _ruleset_cache_key(rs)
        with self._lock:
            cached = self._cache.get(key)
            if cached is not None:
                self.cache_hits += 1
                return cached

        compiled_rules: list[CompiledRule] = []
        for spec in rs.rules:
            if not spec.enabled:
                continue  # RL 1.2: disabled rules are skipped completely
            compiled_rules.append(compile_rule_spec(spec))

        built = build_ruleset(rs.version, rs.default.decision, rs.default.reason, compiled_rules)
        # Filter facts_read so unknown facts are omitted from response.facts (PS 8.2)
        known_facts = tuple(f for f in built.facts_read if is_known_fact(f))
        result = CompiledRuleset(
            version=built.version,
            default_decision=built.default_decision,
            default_reason=built.default_reason,
            rules=built.rules,
            facts_read=known_facts,
        )
        with self._lock:
            self._cache[key] = result
            self.cache_misses += 1
        return result

    @staticmethod
    def inspect(spec: RuleSpec) -> CompilationInspection:
        rule = compile_rule_spec(spec)
        all_facts = [leaf.fact for leaf in leaves(rule.when)]
        known = tuple(dict.fromkeys(f for f in all_facts if not f.startswith("event.") and is_known_fact(f)))
        unknown = tuple(dict.fromkeys(f for f in all_facts if not is_known_fact(f)))
        return CompilationInspection(
            compiled=rule,
            ast_dict=compiled_rule_to_dict(rule),
            facts_read=known,
            unknown_facts=unknown,
        )
