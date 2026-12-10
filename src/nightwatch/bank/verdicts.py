"""Analyst verdict processor (Problem Statement section 10.4).

Applies:
  1. Hold resolution (if ref_seq is a processed HOLD whose state is still OPEN):
       * FRAUD -> release reservation back to sender
       * LEGIT -> capture reservation (+ credit receiver if INTERNAL transfer)
     Every other case (not a HOLD, already resolved, never processed, skipped,
     future, or non-money event) has NO money effect.
  2. Confirmed fraud payee (independent of money effect):
       * FRAUD on any processed TRANSFER (whatever decision it got) permanently
         marks ``counterparty.account_id`` in ``session.confirmed_fraud``.
"""
from __future__ import annotations

from typing import Any

from ..session.session import Session
from .ledger import apply_plan, plan_capture, plan_release


def apply_analyst_verdict(session: Session, p: dict[str, Any]) -> None:
    ref_seq: int = p["ref_seq"]
    verdict: str = p["verdict"]

    rec = session.decisions.get(ref_seq)
    if rec is None:
        return  # never processed, skipped, future, or non-money event

    # 1. Money effect on open HOLDs only
    if rec.decision == "HOLD" and rec.hold_state == "OPEN":
        plan = plan_release(session, ref_seq) if verdict == "FRAUD" else plan_capture(session, ref_seq)
        if plan is not None:
            apply_plan(session, plan)

    # 2. Confirmed fraud payee on any processed TRANSFER, regardless of decision
    if verdict == "FRAUD" and rec.type == "TRANSFER" and rec.counterparty_id is not None:
        session.confirmed_fraud.add(rec.counterparty_id)
