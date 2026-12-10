"""Fact resolution for the rule engine (Rule Language 1.5 - 1.6).

Resolves:
  1. ``event.<path>`` fields on the current event
  2. All 8 built-in facts (including ``counterparty.mins_since_beneficiary_add``)
  3. All 49 ``f.*`` features via the data-driven registry
  4. Anything not in the keyword table -> None (missing)
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from typing import Any, Mapping

from ..history.journal import EventHistory, extract_path
from ..validation.schema import parse_ts
from .calculator import compute_feature_by_name

MONEY_OUT = frozenset({"TRANSFER", "MFS_CASHOUT", "CARD_TXN", "BILL_PAY"})
_EMPTY_HISTORY = EventHistory()


@dataclass(frozen=True)
class FactContext:
    event: Mapping[str, Any]  # validated projection of the current event
    available_before: int  # available balance of event.account_id just before this event
    confirmed_fraud: frozenset[str] | set[str]
    history: EventHistory = _EMPTY_HISTORY
    ts_epoch: int | None = None

    def epoch(self) -> int:
        return parse_ts(self.event["ts"]) if self.ts_epoch is None else self.ts_epoch


def _ts_hour(ts: str) -> int:
    return int(ts[11:13])  # all timestamps are +06:00 (Dhaka) by validation


def _ts_date(ts: str) -> date:
    return date.fromisoformat(ts[:10])


def resolve_fact(name: str, ctx: FactContext) -> Any:
    """Return the fact's value, or None when missing / not applicable / not defined."""
    e = ctx.event
    if name.startswith("event."):
        return extract_path(e, name[6:])
    if name.startswith("f."):
        return compute_feature_by_name(name, e, ctx.epoch(), ctx.history)

    etype = e.get("type")
    money_out = etype in MONEY_OUT
    if name == "account.balance":
        return ctx.available_before if money_out else None
    if name == "txn.hour":
        return _ts_hour(e["ts"]) if money_out else None
    if name == "txn.geo_is_home":
        if money_out and "geo" in e:
            return e["geo"] == e["customer"]["home_geo"]
        return None
    if name == "txn.amount_pct_of_monthly_avg":
        if money_out:
            return (e["amount"] * 100) // max(1, e["customer"]["avg_monthly_out"])
        return None
    if etype == "TRANSFER":
        cp = e["counterparty"]
        if name == "counterparty.is_new":
            return cp["first_seen"] is None
        if name == "counterparty.first_seen_days":
            if cp["first_seen"] is None:
                return None
            return (_ts_date(e["ts"]) - date.fromisoformat(cp["first_seen"])).days
        if name == "counterparty.confirmed_fraud":
            return cp["account_id"] in ctx.confirmed_fraud
        if name == "counterparty.mins_since_beneficiary_add":
            ben_ts = ctx.history.latest_beneficiary_add_ts(e["customer"]["id"], cp["account_id"])
            if ben_ts is None:
                return None
            return (ctx.epoch() - ben_ts) // 60
    return None
