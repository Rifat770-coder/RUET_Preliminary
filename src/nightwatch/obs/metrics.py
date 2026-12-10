"""Thread-safe in-memory metrics for latency, decisions, errors, duplicates, stale seqs, and parse failures."""
from __future__ import annotations

import threading
from collections import deque
from dataclasses import dataclass, field


@dataclass
class Metrics:
    _lock: threading.Lock = field(default_factory=threading.Lock, repr=False)
    requests_total: int = 0
    decisions: dict[str, int] = field(default_factory=lambda: {"APPROVE": 0, "HOLD": 0, "DECLINE": 0, "ACK": 0})
    rule_matches_total: int = 0
    duplicates_total: int = 0
    stale_seq_total: int = 0
    parse_failures_total: int = 0
    errors_by_code: dict[str, int] = field(default_factory=dict)
    _latencies_ms: deque[float] = field(default_factory=lambda: deque(maxlen=10000))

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
