"""Atomic per-session money mutation.

A ``Plan`` is a complete, pre-computed description of one event's effect. ``apply_plan``
validates every precondition first and only then commits, so a plan either applies fully or
not at all (the commit phase is plain assignments that cannot fail).
"""
from __future__ import annotations

from dataclasses import dataclass, field

from ..session.session import DecisionRecord, Session


class LedgerError(Exception):
    """An invariant would be violated; nothing was mutated."""


@dataclass(frozen=True)
class Plan:
    deltas: dict[str, int] = field(default_factory=dict)  # account -> change in available
    freeze: str | None = None
    capacity_bucket: tuple[str, int] | None = None  # consume 1 slot (final HOLD only)
    record: DecisionRecord | None = None  # new decision record to store
    hold_transition: tuple[int, str, str] | None = None  # (seq, expected_state, new_state)
    external_in: int = 0
    external_out: int = 0


def apply_plan(session: Session, plan: Plan) -> None:
    # ---- validate (no mutation) ----
    for acc_id, delta in plan.deltas.items():
        acc = session.accounts.get(acc_id)
        if acc is None:
            raise LedgerError(f"unknown account {acc_id}")
        if acc.available + delta < 0:
            raise LedgerError(f"account {acc_id} would go negative")
    if plan.freeze is not None and plan.freeze not in session.accounts:
        raise LedgerError(f"unknown account {plan.freeze}")
    if plan.record is not None and plan.record.seq in session.decisions:
        raise LedgerError(f"decision for seq {plan.record.seq} already recorded")
    if plan.hold_transition is not None:
        seq, expected, _ = plan.hold_transition
        rec = session.decisions.get(seq)
        if rec is None or rec.hold_state != expected:
            raise LedgerError(f"hold {seq} is not {expected}")
    # ---- commit ----
    for acc_id, delta in plan.deltas.items():
        session.accounts[acc_id].available += delta
    if plan.freeze is not None:
        session.accounts[plan.freeze].frozen = True
    if plan.capacity_bucket is not None:
        session.capacity_used[plan.capacity_bucket] = session.capacity_used.get(plan.capacity_bucket, 0) + 1
    if plan.record is not None:
        session.decisions[plan.record.seq] = plan.record
    if plan.hold_transition is not None:
        session.decisions[plan.hold_transition[0]].hold_state = plan.hold_transition[2]
    session.external_in += plan.external_in
    session.external_out += plan.external_out


def plan_release(session: Session, seq: int) -> Plan | None:
    """FRAUD on an OPEN hold: return the reservation to the sender. None if not an open hold."""
    rec = session.decisions.get(seq)
    if rec is None or rec.hold_state != "OPEN":
        return None
    return Plan(deltas={rec.account_id: rec.amount}, hold_transition=(seq, "OPEN", "RELEASED"))


def plan_capture(session: Session, seq: int) -> Plan | None:
    """LEGIT on an OPEN hold: reservation becomes a final debit (+ credit INTERNAL receiver)."""
    rec = session.decisions.get(seq)
    if rec is None or rec.hold_state != "OPEN":
        return None
    if rec.receiver is not None:
        return Plan(deltas={rec.receiver: rec.amount}, hold_transition=(seq, "OPEN", "CAPTURED"))
    return Plan(hold_transition=(seq, "OPEN", "CAPTURED"), external_out=rec.amount)
