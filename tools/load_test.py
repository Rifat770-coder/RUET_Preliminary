"""Local load and latency test simulating concurrent multi-session rush-hour bursts.

Usage:
  python tools/load_test.py --sessions 10 --burst 30
"""
from __future__ import annotations

import argparse
import asyncio
import json
import sys
import time
from pathlib import Path

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from nightwatch.app import create_app  # noqa: E402


def make_start(sid: str) -> dict:
    ts = "2026-12-10T22:30:00+06:00"
    return {
        "session_id": sid, "seq": 1, "type": "SESSION_START", "ts": ts, "received_at": ts,
        "config": {
            "night_start": ts, "night_end": "2026-12-11T04:00:00+06:00",
            "hold_capacity_per_hour": 5, "gap_timeout_ms": 1500,
            "accounts": [{"account_id": "A-1", "customer_id": "C-1", "balance": 100000}],
            "rules": {
                "version": "R-1",
                "default": {"decision": "APPROVE", "reason": "NONE"},
                "rules": [{
                    "id": "R-1", "priority": 10, "enabled": True,
                    "text": "If the amount is 50000 Taka or more, then hold it for the analysts as an account takeover, and keep checking the rest.",
                }],
            },
        },
    }


def make_tx(sid: str, seq: int) -> dict:
    ts = f"2026-12-10T23:{seq % 60:02d}:00+06:00"
    return {
        "session_id": sid, "seq": seq, "type": "TRANSFER", "ts": ts, "received_at": ts,
        "customer": {"id": "C-1", "segment": "SALARIED", "age_band": "26-35",
                     "account_age_days": 365, "last_active_days": 1,
                     "avg_monthly_out": 30000, "home_geo": "Dhaka"},
        "account_id": "A-1", "amount": 1000, "rail": "NPSB", "device_id": "D-1", "geo": "Dhaka",
        "counterparty": {"account_id": "X-1", "bank": "B", "name": "N", "first_seen": None},
    }


async def run_load(sessions: int, burst: int, url: str | None) -> None:
    if url:
        cm = httpx.AsyncClient(base_url=url.rstrip("/"), timeout=8.0)
    else:
        cm = httpx.AsyncClient(transport=httpx.ASGITransport(app=create_app()), base_url="http://local")

    latencies: list[float] = []
    errors = 0

    async with cm as client:
        async def timed_post(ev: dict) -> httpx.Response:
            nonlocal errors
            t0 = time.perf_counter()
            r = await client.post("/decide", content=json.dumps(ev))
            latencies.append((time.perf_counter() - t0) * 1000)
            if r.status_code != 200:
                errors += 1
            return r

        t_start = time.perf_counter()
        # Start all sessions concurrently
        await asyncio.gather(*(timed_post(make_start(f"LOAD-{i}")) for i in range(sessions)))
        # Run concurrent bursts across all sessions simultaneously
        tasks = [
            timed_post(make_tx(f"LOAD-{i}", seq))
            for i in range(sessions)
            for seq in range(2, burst + 2)
        ]
        await asyncio.gather(*tasks)
        wall_s = time.perf_counter() - t_start

    latencies.sort()
    n = len(latencies)
    p50 = latencies[n // 2]
    p95 = latencies[int(n * 0.95)]
    p99 = latencies[min(n - 1, int(n * 0.99))]
    print(f"Total requests: {n} | Errors: {errors} | Wall: {wall_s:.3f}s | RPS: {n / wall_s:.1f}")
    print(f"Latency (ms): p50={p50:.2f}  p95={p95:.2f}  p99={p99:.2f}  max={latencies[-1]:.2f}")
    if errors:
        raise SystemExit(1)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--sessions", type=int, default=10)
    ap.add_argument("--burst", type=int, default=30)
    ap.add_argument("--url", default=None)
    args = ap.parse_args()
    asyncio.run(run_load(args.sessions, args.burst, args.url))


if __name__ == "__main__":
    main()
