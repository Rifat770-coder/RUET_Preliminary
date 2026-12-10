"""Strict JSON body parsing: exact MALFORMED_JSON semantics."""
from __future__ import annotations

import json
import sys
from typing import Any

from ..errors import malformed_json

# Rulesets/amounts "may exceed 32 bits": never let Python's int-digit guard
# turn a legitimate big integer into a crash.
if hasattr(sys, "set_int_max_str_digits"):
    sys.set_int_max_str_digits(0)


def _reject_constant(name: str) -> Any:
    # NaN / Infinity / -Infinity are not valid JSON.
    raise ValueError(f"invalid JSON constant {name}")


def parse_body(raw: bytes) -> dict[str, Any]:
    """Parse request bytes into a JSON object or raise 400 MALFORMED_JSON."""
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError:
        raise malformed_json() from None
    try:
        value = json.loads(text, parse_constant=_reject_constant)
    except (ValueError, RecursionError):
        raise malformed_json() from None
    if not isinstance(value, dict):
        raise malformed_json()
    return value
