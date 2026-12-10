"""Money mechanics: Problem Statement section 10.2 pipeline as a pure function.

``decide_money`` reads session state but never mutates it: it returns the response body and an
atomic ``Plan``. The engine applies the plan with ``ledger.apply_plan``.
"""
from __future__ import annotations

import json
from typing import Any

from ..features.builtin import FactContext, resolve_fact
from ..rules.evaluator import evaluate_ruleset
from ..session.session import DecisionRecord, Session
from ..validation.schema import parse_ts
from .ledger import Plan

MONEY_IN = frozenset({"SALARY_CREDIT", "REMITTANCE_IN"})


def hour_bucket(ts: str) -> tuple[str, int]:
    """(Dhaka date, Dhaka hour) of an event ts; all timestamps are +06:00."""
    return ts[:10], int(ts[11:13])


def _fmt(v: Any) -> str:
    return json.dumps(v, ensure_ascii=False)


def decide_money(session: Session, p: dict[str, Any]) -> tuple[dict[str, Any], Plan]:
    etype: str = p["type"]
    acct_id: str = p["account_id"]
    amount: int = p["amount"]
    acct = session.accounts[acct_id]

    # Step 1: money coming in
    if etype in MONEY_IN:
        body = {
            "decision": "APPROVE", "reason_codes": ["NONE"], "matched_rules": [], "actions": [],
            "balance_after": acct.available + amount,
            "explanation": f"APPROVE: {amount} Taka credited to {acct_id} ({etype}); no rules apply to incoming money.",
        }
        return body, Plan(deltas={acct_id: amount}, external_in=amount)

    def system_decline(code: str, why: str) -> tuple[dict[str, Any], Plan]:
        body = {
            "decision": "DECLINE", "reason_codes": [code], "matched_rules": [], "actions": [],
            "balance_after": acct.available, "explanation": f"DECLINE ({code}): {why}",
        }
        return body, Plan(record=_record(session, p, "DECLINE", None))

    # Step 2: frozen account
    if acct.frozen:
        return system_decline("ACCOUNT_FROZEN", f"account {acct_id} is frozen.")
    # Step 3: funds
    if acct.available < amount:
        return system_decline(
            "INSUFFICIENT_FUNDS", f"available balance {acct.available} is lower than amount {amount}."
        )

    # Step 4: rule engine (facts computed for every fact an enabled rule reads)
    compiled = session.compiled
    ctx = FactContext(p, acct.available, session.confirmed_fraud, session.history, parse_ts(p["ts"]))
    fact_cache: dict[str, Any] = {}

    def get_fact(name: str) -> Any:
        if name not in fact_cache:
            fact_cache[name] = resolve_fact(name, ctx)
        return fact_cache[name]

    outcome = evaluate_ruleset(compiled, get_fact)
    facts = {name: get_fact(name) for name in compiled.facts_read}
    decision, reasons = outcome.decision, list(outcome.reasons)

    # Step 5: hold capacity
    bucket = hour_bucket(p["ts"])
    if decision == "HOLD" and session.capacity_used.get(bucket, 0) >= session.config.hold_capacity_per_hour:
        decision, reasons = "APPROVE", ["HOLD_CAPACITY_EXCEEDED"]

    # Step 6: freeze
    freeze = decision == "DECLINE" and outcome.freeze
    actions = [{"type": "FREEZE", "account_id": acct_id}] if freeze else []

    # Step 7: apply (as a plan) and describe
    receiver = p["counterparty"]["account_id"] if etype == "TRANSFER" and p["rail"] == "INTERNAL" else None
    record = _record(session, p, decision, receiver)
    if decision == "APPROVE":
        deltas = {acct_id: -amount}
        if receiver is not None:
            deltas[receiver] = deltas.get(receiver, 0) + amount
        plan = Plan(deltas=deltas, record=record, external_out=0 if receiver else amount)
    elif decision == "HOLD":
        record.hold_state = "OPEN"
        plan = Plan(deltas={acct_id: -amount}, record=record, capacity_bucket=bucket)
    else:
        plan = Plan(freeze=acct_id if freeze else None, record=record)

    balance_after = acct.available + plan.deltas.get(acct_id, 0)
    by = f" by {', '.join(outcome.matched)}" if outcome.matched else ""
    fact_txt = ", ".join(f"{k}={_fmt(v)}" for k, v in facts.items())
    body = {
        "decision": decision, "reason_codes": reasons, "matched_rules": list(outcome.matched),
        "actions": actions, "balance_after": balance_after, "facts": facts,
        "explanation": f"{decision}{by} ({', '.join(reasons)}); facts: {fact_txt or 'none'}.",
    }
    return body, plan


def _record(session: Session, p: dict[str, Any], decision: str, receiver: str | None) -> DecisionRecord:
    cp = p.get("counterparty")
    return DecisionRecord(
        seq=p["seq"], type=p["type"], account_id=p["account_id"], amount=p["amount"],
        decision=decision, counterparty_id=cp["account_id"] if cp else None, receiver=receiver,
    )
