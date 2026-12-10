"""Test kit: event builders and a stub compiler that maps rule TEXT -> hand-built AST.

The stub exists only so money mechanics can be tested before the natural-language compiler
is written. It never parses English: rule texts are opaque keys.
"""
from __future__ import annotations

import copy
import json
from typing import Any

from nightwatch.engine import Engine
from nightwatch.errors import CompilationError
from nightwatch.model.events import Ruleset
from nightwatch.model.rules import CompiledRule, CompiledRuleset, Then, build_ruleset
from nightwatch.validation.schema import validate_event

from conftest import CUSTOMER, envelope, make_transfer

TS0 = "2026-12-10T22:30:00+06:00"


def ts_at(minute: int, hour: int = 23) -> str:
    return f"2026-12-10T{hour:02d}:{minute:02d}:00+06:00"


def rule_json(rid: str, text: str, priority: int = 10, enabled: bool = True) -> dict[str, Any]:
    return {"id": rid, "priority": priority, "enabled": enabled, "text": text}


def ruleset_json(rules=(), version="R-1", decision="APPROVE", reason="NONE") -> dict[str, Any]:
    return {"version": version, "default": {"decision": decision, "reason": reason}, "rules": list(rules)}


def start_event(sid="S-1", seq=1, accounts=None, rules=None, hold_cap=5):
    e = envelope(seq, "SESSION_START", TS0)
    e["session_id"] = sid
    e["config"] = {
        "night_start": TS0, "night_end": "2026-12-11T04:00:00+06:00",
        "hold_capacity_per_hour": hold_cap, "gap_timeout_ms": 1500,
        "accounts": accounts or [{"account_id": "A-113", "customer_id": "C-113", "balance": 80000}],
        "rules": rules or ruleset_json(),
    }
    return e


def rules_update(seq, rules, sid="S-1", minute=0):
    e = envelope(seq, "RULES_UPDATE", ts_at(minute)); e["session_id"] = sid
    e["rules"] = rules
    return e


def money(type_: str, seq: int, amount: int, account="A-113", sid="S-1", minute=None, **extra):
    base = envelope(seq, type_, ts_at(minute if minute is not None else min(seq, 59)))
    base["session_id"] = sid
    cust = copy.deepcopy(CUSTOMER)
    base["customer"] = cust
    base["account_id"] = account
    base["amount"] = amount
    if type_ == "SALARY_CREDIT":
        base["source"] = "ACME"
    elif type_ == "REMITTANCE_IN":
        base["source_country"] = "MY"
    elif type_ == "TRANSFER":
        base |= {"rail": "NPSB", "device_id": "D-1", "geo": "Dhaka",
                 "counterparty": {"account_id": "X-1", "bank": "B", "name": "N", "first_seen": None}}
    elif type_ == "MFS_CASHOUT":
        base |= {"agent_id": "AG-1", "geo": "Dhaka"}
    elif type_ == "CARD_TXN":
        base |= {"card_id": "CARD-1", "merchant": {"id": "M-1", "category": "GROCERY", "country": "BD"},
                 "entry_mode": "POS"}
    elif type_ == "BILL_PAY":
        base["biller_category"] = "ELECTRICITY"
    base.update(extra)
    return base


def internal(seq, amount, sender="A-1", receiver="A-2", sid="S-1", minute=None):
    e = money("TRANSFER", seq, amount, account=sender, sid=sid, minute=minute, rail="INTERNAL")
    e["counterparty"] = {"account_id": receiver, "bank": "Byte City Bank", "name": "Rcv", "first_seen": None}
    return e


def verdict(seq, ref_seq, v, sid="S-1"):
    e = envelope(seq, "ANALYST_VERDICT", ts_at(min(seq, 59))); e["session_id"] = sid
    e |= {"ref_seq": ref_seq, "verdict": v}
    return e


class StubCompiler:
    """text -> (when, Then, stop). Rule `enabled`/`priority`/`id` come from the ruleset JSON."""

    def __init__(self, table: dict[str, tuple]):
        self.table = table

    def __call__(self, rs: Ruleset) -> CompiledRuleset:
        rules = []
        for r in rs.rules:
            if r.text not in self.table:
                raise CompilationError(r.text)
            when, then, stop = self.table[r.text]
            rules.append(CompiledRule(r.id, r.priority, when, then, stop, r.enabled))
        return build_ruleset(rs.version, rs.default.decision, rs.default.reason, rules)


def new_engine(table=None) -> Engine:
    return Engine(StubCompiler(table or {}))


def send(engine: Engine, event: dict[str, Any]) -> tuple[int, dict[str, Any]]:
    """Validate like the HTTP layer would, run the engine, return (status, body dict)."""
    status, body = engine.handle_sync(validate_event(copy.deepcopy(event)))
    return status, json.loads(body)


def boot(engine: Engine, accounts=None, rules=None, sid="S-1", hold_cap=5):
    accounts = accounts or [{"account_id": "A-113", "customer_id": "C-113", "balance": 80000}]
    st, _ = send(engine, start_event(sid, accounts=accounts, rules=rules, hold_cap=hold_cap))
    assert st == 200
    return engine.registry.get(sid)
