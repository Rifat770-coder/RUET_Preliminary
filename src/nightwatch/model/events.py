"""Typed (Pydantic) event models.

These are built from events that ``validation.schema.validate_event`` has already
accepted, so they are the typed view the engine works with. The validator stays
the single authority for the exact 400 codes (Pydantic's own error shape never
reaches a client). Models are strict (no coercion), frozen and ignore extras.
"""
from __future__ import annotations

from typing import Annotated, Any, Literal, Union

from pydantic import BaseModel, ConfigDict, Field, TypeAdapter

_CFG = ConfigDict(strict=True, frozen=True, extra="ignore")


class _M(BaseModel):
    model_config = _CFG


class Customer(_M):
    id: str
    segment: Literal["STUDENT", "SALARIED", "BUSINESS", "ELDERLY", "EXPAT_FAMILY", "GENERAL"]
    age_band: Literal["18-25", "26-35", "36-45", "46-59", "60+"]
    account_age_days: int
    last_active_days: int
    avg_monthly_out: int
    home_geo: str


class Counterparty(_M):
    account_id: str
    bank: str
    name: str
    first_seen: str | None


class Merchant(_M):
    id: str
    category: str
    country: str


class Beneficiary(_M):
    account_id: str
    bank: str
    name: str


class AccountSpec(_M):
    account_id: str
    customer_id: str
    balance: int


class RuleSpec(_M):
    id: str
    priority: int
    enabled: bool
    text: str


class RulesetDefault(_M):
    decision: Literal["APPROVE", "HOLD", "DECLINE"]
    reason: str


class Ruleset(_M):
    version: str
    default: RulesetDefault
    rules: list[RuleSpec]


class SessionConfig(_M):
    night_start: str
    night_end: str
    hold_capacity_per_hour: int
    gap_timeout_ms: int
    accounts: list[AccountSpec]
    rules: Ruleset


class _Envelope(_M):
    session_id: str
    seq: int
    ts: str
    received_at: str


class SessionStart(_Envelope):
    type: Literal["SESSION_START"]
    config: SessionConfig


class SessionEnd(_Envelope):
    type: Literal["SESSION_END"]


class RulesUpdate(_Envelope):
    type: Literal["RULES_UPDATE"]
    rules: Ruleset


class SalaryCredit(_Envelope):
    type: Literal["SALARY_CREDIT"]
    customer: Customer
    account_id: str
    amount: int
    source: str


class RemittanceIn(_Envelope):
    type: Literal["REMITTANCE_IN"]
    customer: Customer
    account_id: str
    amount: int
    source_country: str


class Transfer(_Envelope):
    type: Literal["TRANSFER"]
    customer: Customer
    account_id: str
    amount: int
    rail: Literal["NPSB", "BEFTN", "RTGS", "INTERNAL"]
    device_id: str
    geo: str
    counterparty: Counterparty
    memo: str | None = None


class MfsCashout(_Envelope):
    type: Literal["MFS_CASHOUT"]
    customer: Customer
    account_id: str
    amount: int
    agent_id: str
    geo: str
    memo: str | None = None


class CardTxn(_Envelope):
    type: Literal["CARD_TXN"]
    customer: Customer
    account_id: str
    amount: int
    card_id: str
    merchant: Merchant
    entry_mode: Literal["ONLINE", "POS"]


class BillPay(_Envelope):
    type: Literal["BILL_PAY"]
    customer: Customer
    account_id: str
    amount: int
    biller_category: str


class Login(_Envelope):
    type: Literal["LOGIN"]
    customer: Customer
    device_id: str
    geo: str
    success: bool


class DeviceChange(_Envelope):
    type: Literal["DEVICE_CHANGE"]
    customer: Customer
    old_device_id: str
    new_device_id: str


class SimSwap(_Envelope):
    type: Literal["SIM_SWAP"]
    customer: Customer


class PasswordReset(_Envelope):
    type: Literal["PASSWORD_RESET"]
    customer: Customer
    device_id: str
    method: str


class BeneficiaryAdd(_Envelope):
    type: Literal["BENEFICIARY_ADD"]
    customer: Customer
    beneficiary: Beneficiary


class AnalystVerdict(_Envelope):
    type: Literal["ANALYST_VERDICT"]
    ref_seq: int
    verdict: Literal["FRAUD", "LEGIT"]


Event = Annotated[
    Union[
        SessionStart, SessionEnd, RulesUpdate, SalaryCredit, RemittanceIn, Transfer,
        MfsCashout, CardTxn, BillPay, Login, DeviceChange, SimSwap, PasswordReset,
        BeneficiaryAdd, AnalystVerdict,
    ],
    Field(discriminator="type"),
]
_ADAPTER: TypeAdapter[Any] = TypeAdapter(Event)

MoneyEvent = Union[SalaryCredit, RemittanceIn, Transfer, MfsCashout, CardTxn, BillPay]


def to_event(projected: dict[str, Any]) -> Any:
    """Build the typed event from an already-validated projection."""
    return _ADAPTER.validate_python(projected)
