"""Per-night state container. Nothing here is shared between sessions."""
from __future__ import annotations

import asyncio
import threading
from dataclasses import dataclass, field
from typing import Any

from ..history.journal import EventHistory
from ..model.events import Ruleset, SessionConfig
from ..model.rules import CompiledRuleset, empty_ruleset


@dataclass
class Account:
    account_id: str
    customer_id: str
    available: int
    frozen: bool = False


@dataclass(frozen=True)
class Stored:
    """The exact first response for a seq, immutable."""

    payload_hash: str
    status: int
    body: bytes


@dataclass
class DecisionRecord:
    """What we decided for a processed money-out event (needed by analyst verdicts)."""

    seq: int
    type: str
    account_id: str
    amount: int
    decision: str  # final decision after steps 2-6
    counterparty_id: str | None  # TRANSFER payee account
    receiver: str | None  # INTERNAL transfer receiving A- account
    hold_state: str | None = None  # None | OPEN | RELEASED | CAPTURED


@dataclass
class Session:
    session_id: str
    config: SessionConfig
    accounts: dict[str, Account]
    ruleset: Ruleset  # raw spec as received
    compiled: CompiledRuleset
    opening_total: int
    results: dict[int, Stored] = field(default_factory=dict)
    next_seq: int = 1
    skipped: set[int] = field(default_factory=set)
    buffer: dict[int, Any] = field(default_factory=dict)  # seq -> Waiter
    timer_handle: asyncio.TimerHandle | None = field(default=None, repr=False, compare=False)
    decisions: dict[int, DecisionRecord] = field(default_factory=dict)
    capacity_used: dict[tuple[str, int], int] = field(default_factory=dict)
    confirmed_fraud: set[str] = field(default_factory=set)
    history: EventHistory = field(default_factory=EventHistory)
    external_in: int = 0  # money that entered the bank (salary, remittance)
    external_out: int = 0  # money that left the bank (approved/captured non-INTERNAL debits)
    ended: bool = False
    lock: threading.RLock = field(default_factory=threading.RLock, repr=False, compare=False)

    @classmethod
    def from_config(cls, session_id: str, config: SessionConfig) -> "Session":
        accounts = {
            a.account_id: Account(a.account_id, a.customer_id, a.balance)
            for a in config.accounts
        }
        d = config.rules.default
        return cls(
            session_id=session_id, config=config, accounts=accounts, ruleset=config.rules,
            compiled=empty_ruleset(config.rules.version, d.decision, d.reason),
            opening_total=sum(a.available for a in accounts.values()),
        )

    # -- invariant helpers (used by tests and diagnostics) --------------------
    def open_hold_total(self) -> int:
        return sum(r.amount for r in self.decisions.values() if r.hold_state == "OPEN")

    def total_available(self) -> int:
        return sum(a.available for a in self.accounts.values())
