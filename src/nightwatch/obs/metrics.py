"""Thread-safe in-memory metrics for latency, decisions, errors, duplicates, stale seqs, and parse failures."""
from __future__ import annotations

import threading
from collections import deque
from dataclasses import dataclass, field
from typing import Any


@dataclass
class AuditEntry:
    session_id: str
    seq: int
    arrival_time: str
    event_ts: str
    type: str
    account_id: str | None
    customer_id: str | None
    processing_state: str
    http_status: int
    decision: str | None
    reason_codes: list[str]
    matched_rules: list[str]
    has_freeze_action: bool
    balance_after: int | None
    latency_ms: float
    ruleset_version: str | None
    error_code: str | None
    payload: dict[str, Any]
    response: dict[str, Any]


@dataclass
class Metrics:
    _lock: threading.Lock = field(default_factory=threading.Lock, repr=False)
    requests_total: int = 0
    decisions: dict[str, int] = field(default_factory=lambda: {"APPROVE": 0, "HOLD": 0, "DECLINE": 0, "ACK": 0})
    rule_matches_total: int = 0
    duplicates_total: int = 0
    stale_seq_total: int = 0
    out_of_order_total: int = 0
    parse_failures_total: int = 0
    errors_by_code: dict[str, int] = field(default_factory=dict)
    status_counts: dict[str, int] = field(default_factory=dict)
    _latencies_ms: deque[float] = field(default_factory=lambda: deque(maxlen=10000))
    _audit_log: deque[AuditEntry] = field(default_factory=lambda: deque(maxlen=5000))

    def record_audit(self, entry: AuditEntry) -> None:
        with self._lock:
            self._audit_log.append(entry)
            st_key = str(entry.http_status)
            self.status_counts[st_key] = self.status_counts.get(st_key, 0) + 1
            if entry.processing_state == "OUT_OF_ORDER":
                self.out_of_order_total += 1

    def audit_entries(self) -> list[AuditEntry]:
        with self._lock:
            return list(self._audit_log)

    def latency_histogram(self) -> list[dict[str, Any]]:
        buckets = [("0–1ms", 0, 1.0), ("1–2ms", 1.0, 2.0), ("2–5ms", 2.0, 5.0), ("5–50ms", 5.0, 50.0), ("50ms+", 50.0, 1e9)]
        with self._lock:
            lats = list(self._latencies_ms)
        return [
            {"bucket": label, "count": sum(1 for x in lats if lo <= x < hi)}
            for label, lo, hi in buckets
        ]

    def record_success(self, decision: str, matched_count: int, latency_ms: float, duplicate: bool = False) -> None:
        with self._lock:
            self.requests_total += 1
            self._latencies_ms.append(latency_ms)
            if duplicate:
                self.duplicates_total += 1
            else:
                self.decisions[decision] = self.decisions.get(decision, 0) + 1
                self.rule_matches_total += matched_count

    def record_error(self, code: str, latency_ms: float) -> None:
        with self._lock:
            self.requests_total += 1
            self._latencies_ms.append(latency_ms)
            self.errors_by_code[code] = self.errors_by_code.get(code, 0) + 1
            if code == "STALE_SEQ":
                self.stale_seq_total += 1
            elif code == "COMPILATION_FAILED":
                self.parse_failures_total += 1

    def snapshot(self) -> dict[str, object]:
        with self._lock:
            lats = sorted(self._latencies_ms)
            n = len(lats)
            p50 = lats[n // 2] if n else 0.0
            p95 = lats[int(n * 0.95)] if n else 0.0
            p99 = lats[min(n - 1, int(n * 0.99))] if n else 0.0
            return {
                "requests_total": self.requests_total,
                "decisions": dict(self.decisions),
                "rule_matches_total": self.rule_matches_total,
                "duplicates_total": self.duplicates_total,
                "stale_seq_total": self.stale_seq_total,
                "parse_failures_total": self.parse_failures_total,
                "errors_by_code": dict(self.errors_by_code),
                "latency_ms": {"p50": round(p50, 3), "p95": round(p95, 3), "p99": round(p99, 3)},
            }
