"""Data-driven registry of all 49 official features from Rule Language section 2.

Every feature is declared once as a ``FeatureDef``:
  * relevant event types
  * join key (kind + dotted path)
  * inclusive time window in minutes (or None for unbounded latest / mins_since)
  * current-event inclusion flag
  * optional strict-type event filter
  * aggregation mode and target value path
  * empty result (0 or None)
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Callable, Mapping

from ..history.journal import extract_path

EventFilter = Callable[[Mapping[str, Any]], bool]

OUT_TYPES = frozenset({"TRANSFER", "MFS_CASHOUT", "CARD_TXN", "BILL_PAY"})
TRANSFER = frozenset({"TRANSFER"})
MFS = frozenset({"MFS_CASHOUT"})
CARD = frozenset({"CARD_TXN"})
BILL = frozenset({"BILL_PAY"})
LOGIN = frozenset({"LOGIN"})
DEVICE_CHANGE = frozenset({"DEVICE_CHANGE"})
SIM_SWAP = frozenset({"SIM_SWAP"})
PASSWORD_RESET = frozenset({"PASSWORD_RESET"})
TRANSFER_MFS = frozenset({"TRANSFER", "MFS_CASHOUT"})
TRANSFER_LOGIN = frozenset({"TRANSFER", "LOGIN"})

KEY_PATHS: dict[str, str] = {
    "account": "account_id",
    "customer": "customer.id",
    "card": "card_id",
    "device": "device_id",
    "payee": "counterparty.account_id",
}


# Strict-type filters
def _login_failed(e: Mapping[str, Any]) -> bool:
    return e.get("success") is False


def _login_succeeded(e: Mapping[str, Any]) -> bool:
    return e.get("success") is True


def _amount_gte_10000(e: Mapping[str, Any]) -> bool:
    v = e.get("amount")
    return type(v) is int and v >= 10000


def _amount_lte_100(e: Mapping[str, Any]) -> bool:
    v = e.get("amount")
    return type(v) is int and v <= 100


def _first_seen_missing(e: Mapping[str, Any]) -> bool:
    return extract_path(e, "counterparty.first_seen") is None


@dataclass(frozen=True)
class FeatureDef:
    name: str
    event_types: frozenset[str]
    key_kind: str  # account | customer | card | device | payee
    window_min: int | None  # None for unbounded latest / mins_since
    include_current: bool
    agg: str  # count | sum | max | distinct | mins_since | latest
    value_path: str | None = None
    event_filter: EventFilter | None = None
    empty_value: Any = 0

    @property
    def key_path(self) -> str:
        return KEY_PATHS[self.key_kind]


def _build_registry() -> dict[str, FeatureDef]:
    defs: list[FeatureDef] = [
        # --- MFS / Bill / Card ---
        FeatureDef("f.agents_90m", MFS, "account", 90, True, "distinct", "agent_id", None, 0),
        FeatureDef("f.bills_20m", BILL, "account", 20, False, "count", None, None, 0),
        FeatureDef("f.card_cnt_5m", CARD, "card", 5, False, "count", None, None, 0),
        FeatureDef("f.card_count_10m", CARD, "card", 10, False, "count", None, None, 0),
        FeatureDef("f.card_txn_15m", CARD, "card", 15, False, "count", None, None, 0),
        FeatureDef("f.card_30m", CARD, "card", 30, False, "count", None, None, 0),
        FeatureDef("f.small_card_10m", CARD, "card", 10, False, "count", None, _amount_lte_100, 0),
        FeatureDef("f.card_max_30m", CARD, "card", 30, False, "max", "amount", None, None),
        FeatureDef("f.card_max_120m", CARD, "card", 120, True, "max", "amount", None, None),
        FeatureDef("f.cashouts_10m", MFS, "account", 10, False, "count", None, None, 0),
        FeatureDef("f.cash_count_60m", MFS, "customer", 60, False, "count", None, None, 0),
        FeatureDef("f.cash_max_45m", MFS, "account", 45, False, "max", "amount", None, None),

        # --- Payee / Transfer / Customer ---
        FeatureDef("f.cp_senders_30m", TRANSFER, "payee", 30, True, "distinct", "account_id", None, 0),
        FeatureDef("f.payers_60m", TRANSFER, "payee", 60, False, "distinct", "account_id", None, 0),
        FeatureDef("f.senders_15m", TRANSFER, "payee", 15, True, "distinct", "account_id", None, 0),
        FeatureDef("f.senders_to_cp_60m", TRANSFER, "payee", 60, True, "distinct", "account_id", None, 0),
        FeatureDef("f.cust_amt_60m", TRANSFER_LOGIN, "customer", 60, False, "sum", "amount", None, 0),
        FeatureDef("f.tr_max_60m", TRANSFER, "account", 60, False, "max", "amount", None, None),

        # --- Device / Login ---
        FeatureDef("f.dev_big_60m", TRANSFER_MFS, "device", 60, False, "count", None, _amount_gte_10000, 0),
        FeatureDef("f.dev_fail_30m", LOGIN, "device", 30, False, "count", None, _login_failed, 0),
        FeatureDef("f.dev_people_60m", TRANSFER_LOGIN, "device", 60, False, "distinct", "customer.id", None, 0),
        FeatureDef("f.devices_60m", LOGIN, "customer", 60, False, "distinct", "device_id", None, 0),
        FeatureDef("f.failed_25m", LOGIN, "customer", 25, False, "count", None, _login_failed, 0),
        *(
            FeatureDef(f"f.failed_logins_{n}m", LOGIN, "customer", n, False, "count", None, _login_failed, 0)
            for n in (20, 30, 45, 60)
        ),

        # --- Latest values ---
        FeatureDef("f.last_memo", TRANSFER, "account", None, False, "latest", "memo", None, None),
        FeatureDef("f.last_out_memo", TRANSFER_MFS, "account", None, False, "latest", "memo", None, None),
        FeatureDef("f.last_reset_method", PASSWORD_RESET, "customer", None, False, "latest", "method", None, None),
        FeatureDef("f.new_device", DEVICE_CHANGE, "customer", None, False, "latest", "new_device_id", None, None),

        # --- Minutes since ---
        FeatureDef("f.mins_since_device_change", DEVICE_CHANGE, "customer", None, False, "mins_since", None, None, None),
        FeatureDef("f.mins_since_fail", LOGIN, "customer", None, False, "mins_since", None, _login_failed, None),
        FeatureDef("f.mins_since_login", LOGIN, "customer", None, False, "mins_since", None, _login_succeeded, None),
        FeatureDef("f.mins_since_out", OUT_TYPES, "account", None, False, "mins_since", None, None, None),
        FeatureDef("f.mins_since_reset", PASSWORD_RESET, "customer", None, False, "mins_since", None, None, None),
        FeatureDef("f.mins_since_sim_swap", SIM_SWAP, "customer", None, False, "mins_since", None, None, None),

        # --- Outgoing counts & sums ---
        FeatureDef("f.out_cnt_60m", OUT_TYPES, "account", 60, False, "count", None, None, 0),
        *(
            FeatureDef(f"f.out_count_{n}m", OUT_TYPES, "account", n, False, "count", None, None, 0)
            for n in (10, 15, 20, 25, 30)
        ),
        FeatureDef("f.out_new_sum_90m", TRANSFER, "account", 90, False, "sum", "amount", _first_seen_missing, 0),
        FeatureDef("f.out_sum_30m_inc", OUT_TYPES, "account", 30, True, "sum", "amount", None, 0),
        *(
            FeatureDef(f"f.out_sum_{n}m", OUT_TYPES, "account", n, False, "sum", "amount", None, 0)
            for n in (15, 30, 60, 90)
        ),
    ]
    registry = {d.name: d for d in defs}
    assert len(registry) == 49, f"expected 49 official features, got {len(registry)}"
    return registry


FEATURES: dict[str, FeatureDef] = _build_registry()
