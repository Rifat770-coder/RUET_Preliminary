"""Shared test helpers: event factories and the Night 0 file."""
from __future__ import annotations

import copy
import json
from pathlib import Path
from typing import Any

import pytest

ROOT = Path(__file__).resolve().parents[1]
NIGHT0 = ROOT / "docs" / "Night_Watch_Night_0.json"

CUSTOMER = {
    "id": "C-113", "segment": "SALARIED", "age_band": "26-35",
    "avg_monthly_out": 30000, "home_geo": "Rajshahi",
    "account_age_days": 1460, "last_active_days": 1,
}


def envelope(seq: int, type_: str, ts: str = "2026-12-10T23:20:00+06:00") -> dict[str, Any]:
    return {
        "session_id": "S-1", "seq": seq, "type": type_,
        "ts": ts, "received_at": ts,
    }


def make_transfer(seq: int = 6, **over: Any) -> dict[str, Any]:
    e = envelope(seq, "TRANSFER") | {
        "customer": copy.deepcopy(CUSTOMER), "account_id": "A-113", "amount": 15000,
        "rail": "NPSB", "device_id": "D-ff02", "geo": "Dhaka",
        "counterparty": {"account_id": "X-771", "bank": "Eastern Bank",
                         "name": "Rakib Traders", "first_seen": None},
        "memo": "invest bonus",
    }
    e.update(over)
    return e


def make_login(seq: int = 2, **over: Any) -> dict[str, Any]:
    e = envelope(seq, "LOGIN") | {
        "customer": copy.deepcopy(CUSTOMER), "device_id": "D-ff02",
        "geo": "Dhaka", "success": False,
    }
    e.update(over)
    return e


@pytest.fixture(scope="session")
def night0() -> dict[str, Any]:
    return json.loads(NIGHT0.read_text(encoding="utf-8"))
