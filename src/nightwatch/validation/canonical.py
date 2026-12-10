"""Canonical payload identity for duplicate / PAYLOAD_MISMATCH detection (design D3).

Input is the *projected* event (only specified fields, optional nulls dropped),
so unknown fields never matter. ``received_at`` is excluded: it is the network
delivery time and may legitimately differ between deliveries of the same event.
JSON text keeps ``true``, ``1`` and ``"1"`` distinct, so type changes mismatch.
"""
from __future__ import annotations

import hashlib
import json
from typing import Any, Mapping

_EXCLUDED_TOP_LEVEL = frozenset({"received_at"})


def canonical_payload(projected: Mapping[str, Any]) -> str:
    body = {k: v for k, v in projected.items() if k not in _EXCLUDED_TOP_LEVEL}
    return json.dumps(body, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def payload_hash(projected: Mapping[str, Any]) -> str:
    return hashlib.sha256(canonical_payload(projected).encode("utf-8")).hexdigest()
