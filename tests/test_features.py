"""Comprehensive tests for all 49 official features, 8 built-in facts, boundaries, and differential verification."""
from __future__ import annotations

import copy
from datetime import datetime, timedelta, timezone
from typing import Any, Mapping

import pytest
from hypothesis import HealthCheck, given, settings, strategies as st

from nightwatch.features.builtin import FactContext, resolve_fact
from nightwatch.features.calculator import compute_feature, compute_feature_by_name
from nightwatch.features.registry import FEATURES, FeatureDef
from nightwatch.history.journal import EventHistory, extract_path
from nightwatch.model.rules import All, Any_, Compare, Then
from nightwatch.validation.schema import parse_ts

from kit import boot, money, new_engine, rule_json, ruleset_json, rules_update, send

DHAKA = timezone(timedelta(hours=6))
BASE_DT = datetime(2026, 12, 10, 22, 0, 0, tzinfo=DHAKA)


def ts_plus(seconds: int) -> str:
    return (BASE_DT + timedelta(seconds=seconds)).isoformat(timespec="seconds")


def ev(etype: str, seq: int, offset_s: int, **kw: Any) -> dict[str, Any]:
    """Build a lightweight event dict at BASE_DT + offset_s."""
    ts = ts_plus(offset_s)
    cust = kw.pop("customer_id", "C-1")
    e: dict[str, Any] = {
        "session_id": "S-1", "seq": seq, "type": etype, "ts": ts, "received_at": ts,
        "customer": {
            "id": cust, "segment": "SALARIED", "age_band": "26-35",
            "account_age_days": 365, "last_active_days": 1,
            "avg_monthly_out": kw.pop("avg_monthly_out", 20000),
            "home_geo": kw.pop("home_geo", "Dhaka"),
        },
    }
    if etype == "TRANSFER":
        e |= {
            "account_id": kw.pop("account_id", "A-1"),
            "amount": kw.pop("amount", 1000),
            "rail": kw.pop("rail", "NPSB"),
            "device_id": kw.pop("device_id", "D-1"),
            "geo": kw.pop("geo", "Dhaka"),
            "counterparty": {
                "account_id": kw.pop("payee", "X-1"),
                "bank": "Bank", "name": "Payee",
                "first_seen": kw.pop("first_seen", None),
            },
        }
        if "memo" in kw:
            m = kw.pop("memo")
            if m is not None:
                e["memo"] = m
    elif etype == "MFS_CASHOUT":
        e |= {
            "account_id": kw.pop("account_id", "A-1"),
            "amount": kw.pop("amount", 1000),
            "agent_id": kw.pop("agent_id", "AG-1"),
            "geo": kw.pop("geo", "Dhaka"),
        }
        if "device_id" in kw:
            e["device_id"] = kw.pop("device_id")
        if "memo" in kw:
            m = kw.pop("memo")
            if m is not None:
                e["memo"] = m
    elif etype == "CARD_TXN":
        e |= {
            "account_id": kw.pop("account_id", "A-1"),
            "amount": kw.pop("amount", 500),
            "card_id": kw.pop("card_id", "CARD-1"),
            "merchant": {"id": "M-1", "category": "GROCERY", "country": "BD"},
            "entry_mode": "POS",
        }
    elif etype == "BILL_PAY":
        e |= {
            "account_id": kw.pop("account_id", "A-1"),
            "amount": kw.pop("amount", 300),
            "biller_category": "ELECTRICITY",
        }
    elif etype == "LOGIN":
        e |= {
            "device_id": kw.pop("device_id", "D-1"),
            "geo": kw.pop("geo", "Dhaka"),
            "success": kw.pop("success", False),
        }
    elif etype == "DEVICE_CHANGE":
        e |= {
            "old_device_id": kw.pop("old_device_id", "D-0"),
            "new_device_id": kw.pop("new_device_id", "D-2"),
        }
    elif etype == "PASSWORD_RESET":
        e |= {
            "device_id": kw.pop("device_id", "D-1"),
            "method": kw.pop("method", "SMS_OTP"),
        }
    elif etype == "BENEFICIARY_ADD":
        e |= {
            "beneficiary": {
                "account_id": kw.pop("ben_id", "X-1"),
                "bank": "Bank", "name": "Ben",
            },
        }
    elif etype == "SIM_SWAP":
        pass
    e.update(kw)
    return e


def hist(*events: dict[str, Any]) -> EventHistory:
    h = EventHistory()
    for item in events:
        h.append(item)
    return h


def calc(name: str, cur: dict[str, Any], h: EventHistory) -> Any:
    return compute_feature_by_name(name, cur, parse_ts(cur["ts"]), h)


# ==============================================================================
# 1. Registry completeness check
# ==============================================================================
ALL_49_OFFICIAL = {
    "f.agents_90m", "f.bills_20m", "f.card_30m", "f.card_cnt_5m", "f.card_count_10m",
    "f.card_max_120m", "f.card_max_30m", "f.card_txn_15m", "f.cash_count_60m", "f.cash_max_45m",
    "f.cashouts_10m", "f.cp_senders_30m", "f.cust_amt_60m", "f.dev_big_60m", "f.dev_fail_30m",
    "f.dev_people_60m", "f.devices_60m", "f.failed_25m",
    "f.failed_logins_20m", "f.failed_logins_30m", "f.failed_logins_45m", "f.failed_logins_60m",
    "f.last_memo", "f.last_out_memo", "f.last_reset_method",
    "f.mins_since_device_change", "f.mins_since_fail", "f.mins_since_login",
    "f.mins_since_out", "f.mins_since_reset", "f.mins_since_sim_swap",
    "f.new_device", "f.out_cnt_60m",
    "f.out_count_10m", "f.out_count_15m", "f.out_count_20m", "f.out_count_25m", "f.out_count_30m",
    "f.out_new_sum_90m", "f.out_sum_30m_inc",
    "f.out_sum_15m", "f.out_sum_30m", "f.out_sum_60m", "f.out_sum_90m",
    "f.payers_60m", "f.senders_15m", "f.senders_to_cp_60m", "f.small_card_10m", "f.tr_max_60m",
}


def test_registry_has_exact_49_official_features():
    assert set(FEATURES) == ALL_49_OFFICIAL


# ==============================================================================
# 2. One dedicated test per official feature (all 49 covered)
# ==============================================================================
def test_f_agents_90m():
    h = hist(
        ev("MFS_CASHOUT", 1, 0, agent_id="AG-1"),          # outside 90m for t=5401
        ev("MFS_CASHOUT", 2, 1, agent_id="AG-2"),          # at t-90m exact
        ev("MFS_CASHOUT", 3, 100, agent_id="AG-2"),        # duplicate agent
        ev("MFS_CASHOUT", 4, 200, agent_id="AG-3", account_id="A-2"),  # other account
    )
    cur = ev("MFS_CASHOUT", 5, 5401, agent_id="AG-4")      # current qualifies -> +1
    assert calc("f.agents_90m", cur, h) == 2               # AG-2 and AG-4
    # TRANSFER has account_id but is not MFS_CASHOUT -> current does NOT qualify
    cur_tr = ev("TRANSFER", 6, 5401)
    assert calc("f.agents_90m", cur_tr, h) == 1            # only AG-2
    assert calc("f.agents_90m", cur_tr, hist()) == 0


def test_f_bills_20m():
    h = hist(
        ev("BILL_PAY", 1, 0),            # t-1201 -> out
        ev("BILL_PAY", 2, 1),            # t-1200 -> in
        ev("TRANSFER", 3, 10),           # wrong type
        ev("BILL_PAY", 4, 20, account_id="A-2"),  # wrong account
    )
    cur = ev("BILL_PAY", 5, 1201)        # current excluded
    assert calc("f.bills_20m", cur, h) == 1
    assert calc("f.bills_20m", cur, hist()) == 0


@pytest.mark.parametrize("name,window_m", [
    ("f.card_cnt_5m", 5),
    ("f.card_count_10m", 10),
    ("f.card_txn_15m", 15),
    ("f.card_30m", 30),
])
def test_f_card_counts(name, window_m):
    w = window_m * 60
    h = hist(
        ev("CARD_TXN", 1, 0, card_id="CARD-1"),          # t-W-1 -> out
        ev("CARD_TXN", 2, 1, card_id="CARD-1"),          # t-W -> in
        ev("CARD_TXN", 3, 2, card_id="CARD-2"),          # other card
        ev("TRANSFER", 4, 3),                            # wrong type
    )
    cur = ev("CARD_TXN", 5, w + 1, card_id="CARD-1")     # current excluded
    assert calc(name, cur, h) == 1
    assert calc(name, cur, hist()) == 0
    # TRANSFER has no card_id -> missing (None), not 0
    assert calc(name, ev("TRANSFER", 6, w + 1), h) is None


def test_f_card_max_30m():
    h = hist(
        ev("CARD_TXN", 1, 0, amount=9999),               # outside 30m
        ev("CARD_TXN", 2, 1, amount=400),
        ev("CARD_TXN", 3, 50, amount=1200),
    )
    cur = ev("CARD_TXN", 4, 1801, amount=50000)          # current excluded
    assert calc("f.card_max_30m", cur, h) == 1200
    assert calc("f.card_max_30m", cur, hist()) is None


def test_f_card_max_120m():
    h = hist(
        ev("CARD_TXN", 1, 0, amount=99999),              # outside 120m
        ev("CARD_TXN", 2, 1, amount=1200),
    )
    cur = ev("CARD_TXN", 3, 7201, amount=5000)           # current included!
    assert calc("f.card_max_120m", cur, h) == 5000
    assert calc("f.card_max_120m", ev("CARD_TXN", 4, 7201, amount=500), h) == 1200
    assert calc("f.card_max_120m", ev("CARD_TXN", 5, 7201, amount=300), hist()) == 300


def test_f_cash_count_60m():
    h = hist(
        ev("MFS_CASHOUT", 1, 0, customer_id="C-1", account_id="A-1"),   # out
        ev("MFS_CASHOUT", 2, 1, customer_id="C-1", account_id="A-9"),   # same customer -> in
        ev("MFS_CASHOUT", 3, 2, customer_id="C-2", account_id="A-1"),   # other customer -> out
    )
    cur = ev("MFS_CASHOUT", 4, 3601, customer_id="C-1", account_id="A-1")
    assert calc("f.cash_count_60m", cur, h) == 1
    assert calc("f.cash_count_60m", cur, hist()) == 0


def test_f_cash_max_45m():
    h = hist(
        ev("MFS_CASHOUT", 1, 0, amount=9000),            # out
        ev("MFS_CASHOUT", 2, 1, amount=2500),
        ev("MFS_CASHOUT", 3, 10, amount=4200),
    )
    cur = ev("MFS_CASHOUT", 4, 2701, amount=99000)       # current excluded
    assert calc("f.cash_max_45m", cur, h) == 4200
    assert calc("f.cash_max_45m", cur, hist()) is None


def test_f_cashouts_10m():
    h = hist(
        ev("MFS_CASHOUT", 1, 0),
        ev("MFS_CASHOUT", 2, 1),
        ev("MFS_CASHOUT", 3, 2, account_id="A-2"),
    )
    cur = ev("MFS_CASHOUT", 4, 601)
    assert calc("f.cashouts_10m", cur, h) == 1


def test_f_cp_senders_30m():
    h = hist(
        ev("TRANSFER", 1, 0, account_id="A-9", payee="X-1"),   # out
        ev("TRANSFER", 2, 1, account_id="A-1", payee="X-1"),   # in
        ev("TRANSFER", 3, 10, account_id="A-2", payee="X-1"),  # in
    )
    cur = ev("TRANSFER", 4, 1801, account_id="A-3", payee="X-1")  # current included -> 3
    assert calc("f.cp_senders_30m", cur, h) == 3
    assert calc("f.cp_senders_30m", ev("TRANSFER", 5, 1801, account_id="A-1", payee="X-1"), h) == 2
    assert calc("f.cp_senders_30m", ev("CARD_TXN", 6, 1801), h) is None  # no payee key


def test_f_cust_amt_60m():
    h = hist(
        ev("TRANSFER", 1, 0, amount=9999),               # out
        ev("TRANSFER", 2, 1, amount=1500),               # in
        ev("LOGIN", 3, 10, success=True),                # LOGIN has no amount -> skipped
        ev("BILL_PAY", 4, 20, amount=500),               # not TRANSFER/LOGIN -> skipped
        ev("TRANSFER", 5, 30, amount=2500),              # in
    )
    cur = ev("TRANSFER", 6, 3601, amount=8000)           # current excluded
    assert calc("f.cust_amt_60m", cur, h) == 4000
    assert calc("f.cust_amt_60m", cur, hist()) == 0


def test_f_dev_big_60m():
    h = hist(
        ev("TRANSFER", 1, 0, device_id="D-1", amount=20000),      # out
        ev("TRANSFER", 2, 1, device_id="D-1", amount=9999),       # < 10000 -> out
        ev("TRANSFER", 3, 2, device_id="D-1", amount=10000),      # == 10000 -> in
        ev("MFS_CASHOUT", 4, 3, device_id="D-1", amount=15000),   # MFS with device_id -> in
        ev("MFS_CASHOUT", 5, 4, amount=15000),                    # MFS without device_id -> out
    )
    cur = ev("TRANSFER", 6, 3601, device_id="D-1", amount=50000)  # current excluded
    assert calc("f.dev_big_60m", cur, h) == 2
    assert calc("f.dev_big_60m", ev("BILL_PAY", 7, 3601), h) is None  # no device_id


def test_f_dev_fail_30m():
    h = hist(
        ev("LOGIN", 1, 0, device_id="D-1", success=False),  # out
        ev("LOGIN", 2, 1, device_id="D-1", success=False),  # in
        ev("LOGIN", 3, 2, device_id="D-1", success=True),   # success -> out
    )
    cur = ev("TRANSFER", 4, 1801, device_id="D-1")
    assert calc("f.dev_fail_30m", cur, h) == 1


def test_f_dev_people_60m():
    h = hist(
        ev("LOGIN", 1, 0, device_id="D-1", customer_id="C-9"),     # out
        ev("LOGIN", 2, 1, device_id="D-1", customer_id="C-1"),     # in
        ev("TRANSFER", 3, 2, device_id="D-1", customer_id="C-2"),  # in
        ev("TRANSFER", 4, 3, device_id="D-1", customer_id="C-1"),  # dup customer
    )
    cur = ev("TRANSFER", 5, 3601, device_id="D-1", customer_id="C-3")  # current excluded
    assert calc("f.dev_people_60m", cur, h) == 2


def test_f_devices_60m():
    h = hist(
        ev("LOGIN", 1, 0, customer_id="C-1", device_id="D-9"),     # out
        ev("LOGIN", 2, 1, customer_id="C-1", device_id="D-1"),     # in
        ev("LOGIN", 3, 2, customer_id="C-1", device_id="D-2"),     # in
        ev("TRANSFER", 4, 3, customer_id="C-1", device_id="D-3"),  # not LOGIN -> out
    )
    cur = ev("TRANSFER", 5, 3601, customer_id="C-1", device_id="D-4")
    assert calc("f.devices_60m", cur, h) == 2


@pytest.mark.parametrize("name,window_m", [
    ("f.failed_25m", 25),
    ("f.failed_logins_20m", 20),
    ("f.failed_logins_30m", 30),
    ("f.failed_logins_45m", 45),
    ("f.failed_logins_60m", 60),
])
def test_f_failed_logins(name, window_m):
    w = window_m * 60
    h = hist(
        ev("LOGIN", 1, 0, success=False),
        ev("LOGIN", 2, 1, success=False),
        ev("LOGIN", 3, 2, success=True),
        ev("LOGIN", 4, 3, success=False, customer_id="C-2"),
    )
    cur = ev("TRANSFER", 5, w + 1)
    assert calc(name, cur, h) == 1
    assert calc(name, cur, hist()) == 0


def test_f_last_memo():
    h1 = hist(ev("TRANSFER", 1, 0, memo="first"), ev("MFS_CASHOUT", 2, 10, memo="cash"))
    assert calc("f.last_memo", ev("TRANSFER", 3, 20), h1) == "first"
    # Latest TRANSFER has NO memo -> must be None, NOT "first"!
    h2 = hist(ev("TRANSFER", 1, 0, memo="first"), ev("TRANSFER", 2, 10))
    assert calc("f.last_memo", ev("TRANSFER", 3, 20), h2) is None
    assert calc("f.last_memo", ev("TRANSFER", 3, 20), hist()) is None


def test_f_last_out_memo():
    h1 = hist(ev("TRANSFER", 1, 0, memo="first"), ev("MFS_CASHOUT", 2, 10, memo="cash"))
    assert calc("f.last_out_memo", ev("TRANSFER", 3, 20), h1) == "cash"
    h2 = hist(ev("TRANSFER", 1, 0, memo="first"), ev("MFS_CASHOUT", 2, 10))
    assert calc("f.last_out_memo", ev("TRANSFER", 3, 20), h2) is None


def test_f_last_reset_method():
    h = hist(
        ev("PASSWORD_RESET", 1, 0, method="SMS_OTP"),
        ev("PASSWORD_RESET", 2, 10, method="CALL_CENTER"),
    )
    assert calc("f.last_reset_method", ev("TRANSFER", 3, 20), h) == "CALL_CENTER"
    assert calc("f.last_reset_method", ev("TRANSFER", 3, 20), hist()) is None


def test_f_new_device():
    h = hist(
        ev("DEVICE_CHANGE", 1, 0, new_device_id="D-2"),
        ev("DEVICE_CHANGE", 2, 10, new_device_id="D-3"),
    )
    assert calc("f.new_device", ev("TRANSFER", 3, 20), h) == "D-3"
    assert calc("f.new_device", ev("TRANSFER", 3, 20), hist()) is None


def test_f_mins_since_features():
    h = hist(
        ev("DEVICE_CHANGE", 1, 0),
        ev("LOGIN", 2, 60, success=False),
        ev("LOGIN", 3, 120, success=True),
        ev("BILL_PAY", 4, 180),
        ev("PASSWORD_RESET", 5, 240),
        ev("SIM_SWAP", 6, 300),
    )
    # t = 359 -> 59s after SIM_SWAP (rounds down to 0)
    cur = ev("TRANSFER", 7, 359)
    assert calc("f.mins_since_device_change", cur, h) == 5   # 359 // 60 = 5
    assert calc("f.mins_since_fail", cur, h) == 4            # 299 // 60 = 4
    assert calc("f.mins_since_login", cur, h) == 3           # 239 // 60 = 3
    assert calc("f.mins_since_out", cur, h) == 2             # 179 // 60 = 2
    assert calc("f.mins_since_reset", cur, h) == 1           # 119 // 60 = 1
    assert calc("f.mins_since_sim_swap", cur, h) == 0        # 59 // 60 = 0
    for name in ("f.mins_since_device_change", "f.mins_since_fail", "f.mins_since_login",
                 "f.mins_since_out", "f.mins_since_reset", "f.mins_since_sim_swap"):
        assert calc(name, cur, hist()) is None


@pytest.mark.parametrize("name,window_m", [
    ("f.out_count_10m", 10),
    ("f.out_count_15m", 15),
    ("f.out_count_20m", 20),
    ("f.out_count_25m", 25),
    ("f.out_count_30m", 30),
    ("f.out_cnt_60m", 60),
])
def test_f_out_counts(name, window_m):
    w = window_m * 60
    h = hist(
        ev("TRANSFER", 1, 0),      # out
        ev("TRANSFER", 2, 1),      # in
        ev("MFS_CASHOUT", 3, 2),   # in
        ev("CARD_TXN", 4, 3),      # in
        ev("BILL_PAY", 5, 4),      # in
        ev("LOGIN", 6, 5),         # not outgoing
    )
    cur = ev("TRANSFER", 7, w + 1)  # current excluded
    assert calc(name, cur, h) == 4
    assert calc(name, cur, hist()) == 0


def test_f_out_new_sum_90m():
    h = hist(
        ev("TRANSFER", 1, 0, amount=9999, first_seen=None),          # out
        ev("TRANSFER", 2, 1, amount=1000, first_seen=None),          # in
        ev("TRANSFER", 3, 2, amount=2000, first_seen="2026-01-01"),  # known payee -> out
        ev("MFS_CASHOUT", 4, 3, amount=3000),                        # not TRANSFER -> out
        ev("TRANSFER", 5, 4, amount=4000, first_seen=None),          # in
    )
    cur = ev("TRANSFER", 6, 5401, amount=50000, first_seen=None)     # current excluded
    assert calc("f.out_new_sum_90m", cur, h) == 5000


def test_f_out_sum_30m_inc():
    h = hist(
        ev("TRANSFER", 1, 0, amount=9999),       # out
        ev("BILL_PAY", 2, 1, amount=1000),       # in
    )
    cur = ev("CARD_TXN", 3, 1801, amount=2500)   # current included!
    assert calc("f.out_sum_30m_inc", cur, h) == 3500
    assert calc("f.out_sum_30m_inc", cur, hist()) == 2500


@pytest.mark.parametrize("name,window_m", [
    ("f.out_sum_15m", 15),
    ("f.out_sum_30m", 30),
    ("f.out_sum_60m", 60),
    ("f.out_sum_90m", 90),
])
def test_f_out_sums(name, window_m):
    w = window_m * 60
    h = hist(
        ev("TRANSFER", 1, 0, amount=9999),
        ev("TRANSFER", 2, 1, amount=100),
        ev("MFS_CASHOUT", 3, 2, amount=200),
        ev("CARD_TXN", 4, 3, amount=300),
        ev("BILL_PAY", 5, 4, amount=400),
    )
    cur = ev("TRANSFER", 6, w + 1, amount=50000)  # current excluded
    assert calc(name, cur, h) == 1000
    assert calc(name, cur, hist()) == 0


def test_f_payers_60m_vs_senders_to_cp_60m_and_senders_15m():
    h = hist(
        ev("TRANSFER", 1, 0, account_id="A-9", payee="X-1"),     # out for 60m at t=3601
        ev("TRANSFER", 2, 1, account_id="A-1", payee="X-1"),     # in for 60m, out for 15m
        ev("TRANSFER", 3, 2701, account_id="A-2", payee="X-1"),  # in for 60m and 15m (3601-900=2701)
    )
    cur = ev("TRANSFER", 4, 3601, account_id="A-3", payee="X-1")
    assert calc("f.payers_60m", cur, h) == 2          # A-1, A-2 (excludes A-3)
    assert calc("f.senders_to_cp_60m", cur, h) == 3   # A-1, A-2, A-3 (includes A-3)
    assert calc("f.senders_15m", cur, h) == 2         # A-2, A-3 (includes A-3)


def test_f_small_card_10m():
    h = hist(
        ev("CARD_TXN", 1, 0, amount=50),     # out
        ev("CARD_TXN", 2, 1, amount=100),    # == 100 -> in
        ev("CARD_TXN", 3, 2, amount=101),    # > 100 -> out
        ev("CARD_TXN", 4, 3, amount=1),      # in
    )
    cur = ev("CARD_TXN", 5, 601, amount=10)  # current excluded
    assert calc("f.small_card_10m", cur, h) == 2


def test_f_tr_max_60m():
    h = hist(
        ev("TRANSFER", 1, 0, amount=99999),      # out
        ev("TRANSFER", 2, 1, amount=3000),       # in
        ev("MFS_CASHOUT", 3, 2, amount=99999),   # wrong type
        ev("TRANSFER", 4, 3, amount=7000),       # in
    )
    cur = ev("TRANSFER", 5, 3601, amount=80000)  # current excluded
    assert calc("f.tr_max_60m", cur, h) == 7000
    assert calc("f.tr_max_60m", cur, hist()) is None


# ==============================================================================
# 3. Built-in facts & strict type / boundary / undefined tests
# ==============================================================================
def test_builtin_facts_all_8():
    h = hist(
        ev("BENEFICIARY_ADD", 1, 0, customer_id="C-1", ben_id="X-1"),
        ev("BENEFICIARY_ADD", 2, 600, customer_id="C-1", ben_id="X-1"),  # latest at t=600
    )
    cur = ev("TRANSFER", 3, 600 + 179, amount=15000, avg_monthly_out=0,
             home_geo="Rajshahi", geo="Dhaka", payee="X-1", first_seen="2026-12-08")
    ctx = FactContext(cur, available_before=50000, confirmed_fraud={"X-1"}, history=h)
    assert resolve_fact("account.balance", ctx) == 50000
    assert resolve_fact("txn.hour", ctx) == 22
    assert resolve_fact("txn.geo_is_home", ctx) is False
    assert resolve_fact("txn.amount_pct_of_monthly_avg", ctx) == 1500000  # max(1, 0) = 1
    assert resolve_fact("counterparty.is_new", ctx) is False
    assert resolve_fact("counterparty.first_seen_days", ctx) == 2
    assert resolve_fact("counterparty.confirmed_fraud", ctx) is True
    assert resolve_fact("counterparty.mins_since_beneficiary_add", ctx) == 2  # 179 // 60 = 2

    # Missing on CARD_TXN
    card = ev("CARD_TXN", 4, 900, amount=100, avg_monthly_out=300)
    cctx = FactContext(card, available_before=50000, confirmed_fraud={"X-1"}, history=h)
    assert resolve_fact("txn.geo_is_home", cctx) is None
    assert resolve_fact("txn.amount_pct_of_monthly_avg", cctx) == 33
    assert resolve_fact("counterparty.is_new", cctx) is None
    assert resolve_fact("counterparty.first_seen_days", cctx) is None
    assert resolve_fact("counterparty.confirmed_fraud", cctx) is None
    assert resolve_fact("counterparty.mins_since_beneficiary_add", cctx) is None


def test_undefined_feature_returns_none():
    cur = ev("TRANSFER", 1, 0)
    assert calc("f.out_count_5m", cur, hist()) is None
    assert calc("f.risk_score", cur, hist()) is None


def test_strict_type_handling_in_distinct_and_sum():
    # In Python, True == 1, but distinct must treat (bool, True) != (int, 1)
    h = hist(
        ev("MFS_CASHOUT", 1, 10, agent_id=1),
        ev("MFS_CASHOUT", 2, 20, agent_id=True),
        ev("MFS_CASHOUT", 3, 30, agent_id="1"),
    )
    cur = ev("TRANSFER", 4, 40)
    assert calc("f.agents_90m", cur, h) == 3


def test_history_sees_pre_rules_update_and_declined_events_via_engine():
    # Night 0 scenario with stubbed ASTs: failed logins before RULES_UPDATE are seen!
    r_ato_03 = (
        All((Compare("f.failed_logins_45m", "gte", 2), Compare("f.mins_since_sim_swap", "lte", 60))),
        Then("HOLD", "ACCOUNT_TAKEOVER"),
        False,
    )
    e = new_engine({"r3": r_ato_03})
    boot(e, accounts=[{"account_id": "A-113", "customer_id": "C-113", "balance": 80000}])
    # Two failed logins + SIM swap BEFORE rules update
    l1 = {
        "session_id": "S-1", "seq": 2, "type": "LOGIN",
        "ts": "2026-12-10T22:40:00+06:00", "received_at": "2026-12-10T22:40:00+06:00",
        "customer": {"id": "C-113", "segment": "SALARIED", "age_band": "26-35",
                     "account_age_days": 100, "last_active_days": 1, "avg_monthly_out": 30000, "home_geo": "Dhaka"},
        "device_id": "D-1", "geo": "Dhaka", "success": False,
    }
    l2 = copy.deepcopy(l1) | {"seq": 3, "ts": "2026-12-10T23:03:00+06:00", "received_at": "2026-12-10T23:03:00+06:00"}
    sw = {
        "session_id": "S-1", "seq": 4, "type": "SIM_SWAP",
        "ts": "2026-12-10T23:05:00+06:00", "received_at": "2026-12-10T23:05:00+06:00",
        "customer": l1["customer"],
    }
    send(e, l1)
    send(e, l2)
    send(e, sw)
    send(e, rules_update(5, ruleset_json([rule_json("R-ATO-03", "r3", 20)], version="R-2"), minute=10))
    _, b = send(e, money("TRANSFER", 6, 15000, account="A-113", minute=20))
    assert b["decision"] == "HOLD"
    assert b["facts"] == {"f.failed_logins_45m": 2, "f.mins_since_sim_swap": 15}


# ==============================================================================
# 4. Differential test: indexed EventHistory vs naive full-scan reference
# ==============================================================================
def _naive_compute(fdef: FeatureDef, cur: Mapping[str, Any], cur_ts: int, all_events: list[Mapping[str, Any]]) -> Any:
    key_val = extract_path(cur, fdef.key_path)
    if key_val is None:
        return None
    key_sig = (type(key_val), key_val)

    def matches_base(item: Mapping[str, Any]) -> bool:
        if item.get("type") not in fdef.event_types:
            return False
        kv = extract_path(item, fdef.key_path)
        if kv is None or (type(kv), kv) != key_sig:
            return False
        return fdef.event_filter is None or fdef.event_filter(item)

    if fdef.agg in ("latest", "mins_since"):
        matched = [item for item in all_events if matches_base(item)]
        if not matched:
            return None
        last = matched[-1]
        if fdef.agg == "latest":
            return extract_path(last, fdef.value_path)  # type: ignore[arg-type]
        return (cur_ts - parse_ts(last["ts"])) // 60

    lo = cur_ts - (fdef.window_min or 0) * 60
    pool = [
        item for item in all_events
        if matches_base(item) and lo <= parse_ts(item["ts"]) <= cur_ts
    ]
    if fdef.include_current and matches_base(cur):
        pool.append(cur)
    if not pool:
        return fdef.empty_value
    if fdef.agg == "count":
        return len(pool)
    if fdef.agg == "sum":
        return sum(v for item in pool if type(v := extract_path(item, fdef.value_path)) is int)  # type: ignore[arg-type]
    if fdef.agg == "max":
        vals = [v for item in pool if type(v := extract_path(item, fdef.value_path)) is int]  # type: ignore[arg-type]
        return max(vals) if vals else None
    if fdef.agg == "distinct":
        return len({(type(v), v) for item in pool if (v := extract_path(item, fdef.value_path)) is not None})  # type: ignore[arg-type]
    raise AssertionError(fdef.agg)


@settings(max_examples=80, deadline=None, suppress_health_check=[HealthCheck.too_slow])
@given(
    specs=st.lists(
        st.tuples(
            st.sampled_from(["TRANSFER", "MFS_CASHOUT", "CARD_TXN", "BILL_PAY", "LOGIN",
                             "DEVICE_CHANGE", "SIM_SWAP", "PASSWORD_RESET", "BENEFICIARY_ADD"]),
            st.integers(1, 900),        # dt step in seconds
            st.sampled_from(["A-1", "A-2"]),
            st.sampled_from(["C-1", "C-2"]),
            st.sampled_from(["D-1", "D-2"]),
            st.sampled_from(["X-1", "X-2"]),
            st.sampled_from([50, 100, 5000, 10000, 25000]),
            st.booleans(),              # success / has_memo / first_seen
        ),
        min_size=2, max_size=25,
    )
)
def test_differential_all_49_features(specs):
    h = EventHistory()
    raw_list: list[dict[str, Any]] = []
    t = 0
    for seq, (etype, dt, acct, cust, dev, payee, amt, flag) in enumerate(specs[:-1], start=1):
        t += dt
        item = ev(
            etype, seq, t, account_id=acct, customer_id=cust, device_id=dev, payee=payee,
            amount=amt, success=flag, memo=("hello" if flag else None),
            first_seen=(None if flag else "2026-01-01"),
            agent_id=("AG-1" if flag else "AG-2"),
            card_id=("CARD-1" if flag else "CARD-2"),
        )
        h.append(item)
        raw_list.append(item)

    etype, dt, acct, cust, dev, payee, amt, flag = specs[-1]
    t += dt
    cur = ev(
        etype, len(specs), t, account_id=acct, customer_id=cust, device_id=dev, payee=payee,
        amount=amt, success=flag, memo=("hello" if flag else None),
        first_seen=(None if flag else "2026-01-01"),
        agent_id=("AG-1" if flag else "AG-2"),
        card_id=("CARD-1" if flag else "CARD-2"),
    )
    cur_ts = parse_ts(cur["ts"])
    for name, fdef in FEATURES.items():
        got = compute_feature(fdef, cur, cur_ts, h)
        want = _naive_compute(fdef, cur, cur_ts, raw_list)
        assert got == want, f"{name}: got={got!r}, want={want!r}"
