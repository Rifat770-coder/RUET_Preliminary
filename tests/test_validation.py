from __future__ import annotations

import copy
import json

import pytest

from nightwatch.errors import ApiError
from nightwatch.validation.canonical import payload_hash
from nightwatch.validation.parse import parse_body
from nightwatch.validation.schema import validate_event

from conftest import envelope, make_login, make_transfer


def code(fn, *a):
    with pytest.raises(ApiError) as ei:
        fn(*a)
    return ei.value.status, ei.value.code


# ---------------- parse ----------------
@pytest.mark.parametrize("raw", [b"", b"{", b"[]", b"1", b'"x"', b"null", b"true",
                                 b'{"a":NaN}', b'{"a":Infinity}', b'{"a":-Infinity}', b"\xff\xfe"])
def test_malformed(raw):
    assert code(parse_body, raw) == (400, "MALFORMED_JSON")


def test_parse_ok_and_bigint():
    assert parse_body(b'{"a": 123456789012345678901234567890}')["a"] == 123456789012345678901234567890


# ---------------- Night 0 events are valid ----------------
def test_night0_events_validate(night0):
    for d in night0["deliveries"]:
        out = validate_event(d["event"])
        assert out["seq"] == d["event"]["seq"]


# ---------------- envelope / type ----------------
def test_unknown_type():
    assert code(validate_event, envelope(1, "NOPE")) == (400, "UNKNOWN_TYPE")


def test_type_missing_null_wrong():
    e = envelope(1, "LOGIN"); del e["type"]
    assert code(validate_event, e) == (400, "MISSING_FIELD")
    e["type"] = None
    assert code(validate_event, e) == (400, "MISSING_FIELD")
    e["type"] = 5
    assert code(validate_event, e) == (400, "INVALID_FIELD")


@pytest.mark.parametrize("field", ["session_id", "seq", "ts", "received_at"])
def test_envelope_missing_and_null(field):
    e = make_login()
    del e[field]
    assert code(validate_event, e) == (400, "MISSING_FIELD")
    e[field] = None
    assert code(validate_event, e) == (400, "MISSING_FIELD")


@pytest.mark.parametrize("seq", [0, -1, 1.0, "1", True, 1.5])
def test_bad_seq(seq):
    assert code(validate_event, make_login(seq=2) | {"seq": seq}) == (400, "INVALID_FIELD")


@pytest.mark.parametrize("ts", [
    "2026-12-10 23:20:00+06:00", "2026-12-10T23:20:00Z", "2026-12-10T23:20:00+05:00",
    "2026-12-10T23:20:00", "2026-13-10T23:20:00+06:00", "2026-12-10T25:20:00+06:00",
    "2026-12-10T23:20:00.5+06:00", 12345, "", "2026-12-10T23:20:00+06:00 ",
])
def test_bad_ts(ts):
    assert code(validate_event, make_login() | {"ts": ts}) == (400, "INVALID_FIELD")
    assert code(validate_event, make_login() | {"received_at": ts}) == (400, "INVALID_FIELD")


# ---------------- money fields ----------------
@pytest.mark.parametrize("amount", [0, -5, 1.5, 100.0, "100", True, [1]])
def test_bad_amount(amount):
    assert code(validate_event, make_transfer(amount=amount)) == (400, "INVALID_FIELD")


def test_amount_bigint_ok():
    assert validate_event(make_transfer(amount=10**20))["amount"] == 10**20


def test_bad_rail_and_enum_case():
    assert code(validate_event, make_transfer(rail="SWIFT")) == (400, "INVALID_FIELD")
    assert code(validate_event, make_transfer(rail="npsb")) == (400, "INVALID_FIELD")


@pytest.mark.parametrize("field", ["account_id", "amount", "rail", "device_id", "geo",
                                   "counterparty", "customer"])
def test_transfer_missing_and_null(field):
    e = make_transfer(); del e[field]
    assert code(validate_event, e) == (400, "MISSING_FIELD")
    e[field] = None
    assert code(validate_event, e) == (400, "MISSING_FIELD")


def test_memo_optional():
    e = make_transfer(); del e["memo"]
    assert "memo" not in validate_event(e)
    e["memo"] = None
    assert "memo" not in validate_event(e)
    e["memo"] = ""
    assert validate_event(e)["memo"] == ""
    e["memo"] = 5
    assert code(validate_event, e) == (400, "INVALID_FIELD")


def test_first_seen_key_required_value_nullable():
    e = make_transfer()
    del e["counterparty"]["first_seen"]
    assert code(validate_event, e) == (400, "MISSING_FIELD")
    e = make_transfer(); e["counterparty"]["first_seen"] = "2026-12-01"
    assert validate_event(e)["counterparty"]["first_seen"] == "2026-12-01"
    e["counterparty"]["first_seen"] = "2026-13-01"
    assert code(validate_event, e) == (400, "INVALID_FIELD")
    e["counterparty"]["first_seen"] = "2026/12/01"
    assert code(validate_event, e) == (400, "INVALID_FIELD")
    e["counterparty"]["first_seen"] = 20261201
    assert code(validate_event, e) == (400, "INVALID_FIELD")


def test_customer_block_validation():
    for k, bad in [("segment", "VIP"), ("age_band", "70+"), ("avg_monthly_out", -1),
                   ("account_age_days", 1.5), ("last_active_days", True)]:
        e = make_transfer(); e["customer"][k] = bad
        assert code(validate_event, e) == (400, "INVALID_FIELD"), k
    e = make_transfer(); e["customer"]["avg_monthly_out"] = 0
    validate_event(e)  # zero is legal


def test_login_success_must_be_bool():
    for bad in [1, 0, "true", None]:
        e = make_login(success=bad)
        want = "MISSING_FIELD" if bad is None else "INVALID_FIELD"
        assert code(validate_event, e) == (400, want)


def test_verdict_enum_and_ref_seq():
    e = envelope(9, "ANALYST_VERDICT") | {"ref_seq": 6, "verdict": "FRAUD"}
    validate_event(e)
    assert code(validate_event, e | {"verdict": "fraud"}) == (400, "INVALID_FIELD")
    assert code(validate_event, e | {"ref_seq": 0}) == (400, "INVALID_FIELD")
    assert code(validate_event, e | {"ref_seq": "6"}) == (400, "INVALID_FIELD")


def test_session_start_config(night0):
    e = copy.deepcopy(night0["deliveries"][0]["event"])
    validate_event(e)
    for k in ["night_start", "night_end", "hold_capacity_per_hour", "gap_timeout_ms",
              "accounts", "rules"]:
        bad = copy.deepcopy(e); del bad["config"][k]
        assert code(validate_event, bad) == (400, "MISSING_FIELD"), k
    bad = copy.deepcopy(e); bad["config"]["hold_capacity_per_hour"] = -1
    assert code(validate_event, bad) == (400, "INVALID_FIELD")
    bad = copy.deepcopy(e); bad["config"]["accounts"][0]["balance"] = "80000"
    assert code(validate_event, bad) == (400, "INVALID_FIELD")
    bad = copy.deepcopy(e); bad["config"]["accounts"] = {}
    assert code(validate_event, bad) == (400, "INVALID_FIELD")
    bad = copy.deepcopy(e); bad["config"]["rules"]["default"]["decision"] = "ACK"
    assert code(validate_event, bad) == (400, "INVALID_FIELD")


def test_session_end_has_no_extra_requirements():
    validate_event(envelope(7, "SESSION_END"))


# ---------------- projection / hash ----------------
def test_unknown_fields_ignored_and_dropped():
    e = make_transfer() | {"surprise": 1}
    e["customer"]["extra"] = "x"
    out = validate_event(e)
    assert "surprise" not in out and "extra" not in out["customer"]


def test_hash_ignores_received_at_key_order_unknown_fields():
    a = validate_event(make_transfer())
    b = validate_event(make_transfer() | {"received_at": "2026-12-10T23:59:59+06:00", "zzz": 1})
    assert payload_hash(a) == payload_hash(b)
    c = json.loads(json.dumps(make_transfer()))
    c = dict(reversed(list(c.items())))
    assert payload_hash(validate_event(c)) == payload_hash(a)


def test_hash_detects_real_changes():
    base = payload_hash(validate_event(make_transfer()))
    assert payload_hash(validate_event(make_transfer(amount=15001))) != base
    assert payload_hash(validate_event(make_transfer(memo="other"))) != base
    assert payload_hash(validate_event(make_transfer(ts="2026-12-10T23:20:01+06:00"))) != base


def test_hash_memo_absent_equals_null():
    a = make_transfer(); del a["memo"]
    b = make_transfer(memo=None)
    assert payload_hash(validate_event(a)) == payload_hash(validate_event(b))


def test_hash_type_sensitive():
    a = validate_event(envelope(3, "LOGIN") | make_login(seq=3, success=False))
    b = copy.deepcopy(a); b["customer"]["id"] = "C-113 "
    assert payload_hash(a) != payload_hash(b)
