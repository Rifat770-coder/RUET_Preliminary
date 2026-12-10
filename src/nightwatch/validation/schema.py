"""Declarative request schema (Problem Statement sections 7 and 8.4).

One spec tree drives BOTH validation and projection: the validated event
contains only the fields the specification lists ("fields that are not listed
may appear on any event. Ignore them"), so unknown fields can never influence
processing, hashing or facts.

Error rules:
  * key absent, or value null (when not optional/nullable) -> 400 MISSING_FIELD
  * wrong JSON type / impossible value                    -> 400 INVALID_FIELD
  * ``type`` not one of the 15 event types                -> 400 UNKNOWN_TYPE
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from typing import Any, Mapping

from ..errors import invalid_field, missing_field, unknown_type

DHAKA = timezone(timedelta(hours=6))

_TS_RE = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\+06:00$", re.ASCII)
_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$", re.ASCII)


# --------------------------------------------------------------------------
# Spec nodes
# --------------------------------------------------------------------------
@dataclass(frozen=True)
class F:
    kind: str  # str | int | bool | enum | ts | date | obj | list
    opt: bool = False  # key may be absent or null (e.g. memo)
    nullable: bool = False  # key required, value may be null (counterparty.first_seen)
    min: int | None = None
    values: frozenset[str] | None = None
    fields: Mapping[str, "F"] | None = None
    item: "F | None" = None


def S(**kw: Any) -> F:
    return F("str", **kw)


def I(min: int | None = None, **kw: Any) -> F:  # noqa: E743
    return F("int", min=min, **kw)


def B(**kw: Any) -> F:
    return F("bool", **kw)


def E(*values: str, **kw: Any) -> F:
    return F("enum", values=frozenset(values), **kw)


def TS(**kw: Any) -> F:
    return F("ts", **kw)


def D(**kw: Any) -> F:
    return F("date", **kw)


def O(fields: Mapping[str, F], **kw: Any) -> F:  # noqa: E741
    return F("obj", fields=fields, **kw)


def L(item: F, **kw: Any) -> F:
    return F("list", item=item, **kw)


# --------------------------------------------------------------------------
# Enumerations (Problem Statement 7.4, 7.5, 8.3)
# --------------------------------------------------------------------------
EVENT_TYPES = frozenset(
    {
        "SESSION_START", "SESSION_END", "RULES_UPDATE",
        "SALARY_CREDIT", "REMITTANCE_IN",
        "TRANSFER", "MFS_CASHOUT", "CARD_TXN", "BILL_PAY",
        "LOGIN", "DEVICE_CHANGE", "SIM_SWAP", "PASSWORD_RESET",
        "BENEFICIARY_ADD", "ANALYST_VERDICT",
    }
)
MONEY_IN_TYPES = frozenset({"SALARY_CREDIT", "REMITTANCE_IN"})
MONEY_OUT_TYPES = frozenset({"TRANSFER", "MFS_CASHOUT", "CARD_TXN", "BILL_PAY"})
MONEY_TYPES = MONEY_IN_TYPES | MONEY_OUT_TYPES

DECISIONS = ("APPROVE", "HOLD", "DECLINE")
REASONS = (
    "ACCOUNT_TAKEOVER", "MULE_ACTIVITY", "SOCIAL_ENGINEERING_SCAM",
    "CARD_TESTING", "DORMANT_REACTIVATION", "NONE",
)

# --------------------------------------------------------------------------
# Blocks
# --------------------------------------------------------------------------
CUSTOMER = O(
    {
        "id": S(),
        "segment": E("STUDENT", "SALARIED", "BUSINESS", "ELDERLY", "EXPAT_FAMILY", "GENERAL"),
        "age_band": E("18-25", "26-35", "36-45", "46-59", "60+"),
        "account_age_days": I(0),
        "last_active_days": I(0),
        "avg_monthly_out": I(0),
        "home_geo": S(),
    }
)
COUNTERPARTY = O(
    {"account_id": S(), "bank": S(), "name": S(), "first_seen": D(nullable=True)}
)
MERCHANT = O({"id": S(), "category": S(), "country": S()})
BENEFICIARY = O({"account_id": S(), "bank": S(), "name": S()})
RULESET = O(
    {
        "version": S(),
        "default": O({"decision": E(*DECISIONS), "reason": E(*REASONS)}),
        "rules": L(
            O({"id": S(), "priority": I(), "enabled": B(), "text": S()})
        ),
    }
)
CONFIG = O(
    {
        "night_start": TS(),
        "night_end": TS(),
        "hold_capacity_per_hour": I(0),
        "gap_timeout_ms": I(0),
        "accounts": L(O({"account_id": S(), "customer_id": S(), "balance": I(0)})),
        "rules": RULESET,
    }
)

ENVELOPE: dict[str, F] = {
    "session_id": S(),
    "seq": I(1),
    "ts": TS(),
    "received_at": TS(),
}

_MEMO = S(opt=True)
TYPE_FIELDS: dict[str, dict[str, F]] = {
    "SESSION_START": {"config": CONFIG},
    "SESSION_END": {},
    "RULES_UPDATE": {"rules": RULESET},
    "SALARY_CREDIT": {"customer": CUSTOMER, "account_id": S(), "amount": I(1), "source": S()},
    "REMITTANCE_IN": {
        "customer": CUSTOMER, "account_id": S(), "amount": I(1), "source_country": S(),
    },
    "TRANSFER": {
        "customer": CUSTOMER, "account_id": S(), "amount": I(1),
        "rail": E("NPSB", "BEFTN", "RTGS", "INTERNAL"),
        "device_id": S(), "geo": S(), "counterparty": COUNTERPARTY, "memo": _MEMO,
    },
    "MFS_CASHOUT": {
        "customer": CUSTOMER, "account_id": S(), "amount": I(1),
        "agent_id": S(), "geo": S(), "memo": _MEMO,
    },
    "CARD_TXN": {
        "customer": CUSTOMER, "account_id": S(), "amount": I(1), "card_id": S(),
        "merchant": MERCHANT, "entry_mode": E("ONLINE", "POS"),
    },
    "BILL_PAY": {
        "customer": CUSTOMER, "account_id": S(), "amount": I(1), "biller_category": S(),
    },
    "LOGIN": {"customer": CUSTOMER, "device_id": S(), "geo": S(), "success": B()},
    "DEVICE_CHANGE": {"customer": CUSTOMER, "old_device_id": S(), "new_device_id": S()},
    "SIM_SWAP": {"customer": CUSTOMER},
    "PASSWORD_RESET": {"customer": CUSTOMER, "device_id": S(), "method": S()},
    "BENEFICIARY_ADD": {"customer": CUSTOMER, "beneficiary": BENEFICIARY},
    "ANALYST_VERDICT": {"ref_seq": I(1), "verdict": E("FRAUD", "LEGIT")},
}


# --------------------------------------------------------------------------
# Timestamp helpers (all timestamps are +06:00, whole seconds)
# --------------------------------------------------------------------------
def parse_ts(value: str) -> int:
    """Return epoch seconds for a validated ``YYYY-MM-DDTHH:MM:SS+06:00``."""
    if not _TS_RE.match(value):
        raise ValueError(value)
    return int(datetime.fromisoformat(value).timestamp())


def parse_date(value: str) -> date:
    if not _DATE_RE.match(value):
        raise ValueError(value)
    return date.fromisoformat(value)


# --------------------------------------------------------------------------
# Validation + projection
# --------------------------------------------------------------------------
def _check(value: Any, spec: F) -> Any:
    k = spec.kind
    if k == "str":
        if type(value) is not str:
            raise invalid_field()
        return value
    if k == "int":
        if type(value) is not int:  # bool and float are NOT integers
            raise invalid_field()
        if spec.min is not None and value < spec.min:
            raise invalid_field()
        return value
    if k == "bool":
        if type(value) is not bool:
            raise invalid_field()
        return value
    if k == "enum":
        if type(value) is not str or value not in spec.values:  # type: ignore[operator]
            raise invalid_field()
        return value
    if k == "ts":
        if type(value) is not str:
            raise invalid_field()
        try:
            parse_ts(value)
        except ValueError:
            raise invalid_field() from None
        return value
    if k == "date":
        if type(value) is not str:
            raise invalid_field()
        try:
            parse_date(value)
        except ValueError:
            raise invalid_field() from None
        return value
    if k == "obj":
        if type(value) is not dict:
            raise invalid_field()
        return _validate_obj(value, spec.fields)  # type: ignore[arg-type]
    if k == "list":
        if type(value) is not list:
            raise invalid_field()
        return [_check_item(v, spec.item) for v in value]  # type: ignore[arg-type]
    raise AssertionError(k)


def _check_item(value: Any, spec: F) -> Any:
    if value is None:
        raise missing_field()
    return _check(value, spec)


def _validate_obj(obj: Mapping[str, Any], fields: Mapping[str, F]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for name, spec in fields.items():
        if name not in obj:
            if spec.opt:
                continue
            raise missing_field()
        value = obj[name]
        if value is None:
            if spec.opt:
                continue  # optional null == absent
            if spec.nullable:
                out[name] = None
                continue
            raise missing_field()
        out[name] = _check(value, spec)
    return out


def validate_event(obj: Mapping[str, Any]) -> dict[str, Any]:
    """Validate one decoded request object and return its projection.

    Raises ApiError (400) with the exact code on any problem. The projection
    contains only specified fields; optional nulls are dropped.
    """
    if "type" not in obj or obj["type"] is None:
        raise missing_field()
    etype = obj["type"]
    if type(etype) is not str:
        raise invalid_field()
    if etype not in EVENT_TYPES:
        raise unknown_type()
    fields = dict(ENVELOPE)
    fields["type"] = S()
    fields.update(TYPE_FIELDS[etype])
    return _validate_obj(obj, fields)
