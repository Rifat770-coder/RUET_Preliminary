"""Replay a Night Watch JSON file (respecting concurrent OOO waves) and diff every graded field.

Usage:
  python tools/replay_night.py docs/Night_Watch_Night_0.json
  python tools/replay_night.py docs/Night_Watch_Night_0.json --url http://127.0.0.1:8000
"""
from __future__ import annotations

import argparse
import asyncio
import json
import sys
from pathlib import Path
from typing import Any

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from nightwatch.app import create_app  # noqa: E402

GRADED_FIELDS = ("decision", "reason_codes", "matched_rules", "actions", "balance_after", "facts")


def _compare(seq: int, got_status: int, got_body: dict[str, Any], exp_status: int, exp_body: dict[str, Any]) -> list[str]:
    errs: list[str] = []
    if got_status != exp_status:
        errs.append(f"seq {seq}: status got={got_status} want={exp_status}")
    for k in GRADED_FIELDS:
        if k in exp_body and got_body.get(k) != exp_body[k]:
            errs.append(f"seq {seq}: {k} got={got_body.get(k)!r} want={exp_body[k]!r}")
    return errs


async def replay(path: Path, url: str | None) -> int:
    data = json.loads(path.read_text(encoding="utf-8"))
    deliveries = data["deliveries"]
    waves = data.get("waves", [])

    if url:
        client_cm = httpx.AsyncClient(base_url=url.rstrip("/"), timeout=8.0)
    else:
        client_cm = httpx.AsyncClient(transport=httpx.ASGITransport(app=create_app()), base_url="http://local")

    failures: list[str] = []
    async with client_cm as client:
        h = await client.get("/health")
        if h.status_code != 200 or h.json() != {"status": "ok"}:
            print(f"FAIL /health: {h.status_code} {h.text}")
            return 1

        i = 0
        while i < len(deliveries):
            d = deliveries[i]
            if d.get("wave") == "ooo" and "block" in d:
                block_id = d["block"]
                block_items: dict[int, dict[str, Any]] = {}
                while i < len(deliveries) and deliveries[i].get("block") == block_id:
                    item = deliveries[i]
                    block_items[item["event"]["seq"]] = item
                    i += 1
                order = waves[block_id]["order"] if block_id < len(waves) else list(block_items)

                async def send_staggered(item: dict[str, Any], delay: float) -> tuple[dict[str, Any], httpx.Response]:
                    await asyncio.sleep(delay)
                    r = await client.post("/decide", content=json.dumps(item["event"]))
                    return item, r

                results = await asyncio.gather(*(
                    send_staggered(block_items[seq], idx * 0.03)
                    for idx, seq in enumerate(order)
                    if seq in block_items
                ))
                for item, r in results:
                    failures.extend(_compare(item["event"]["seq"], r.status_code, r.json(), item["status"], item["body"]))
            else:
                r = await client.post("/decide", content=json.dumps(d["event"]))
                failures.extend(_compare(d["event"]["seq"], r.status_code, r.json(), d["status"], d["body"]))
                i += 1

    if failures:
        print(f"FAIL ({len(failures)} mismatches):")
        for f in failures:
            print("  -", f)
        return 1
    print(f"PASS: {path.name} ({len(deliveries)} deliveries matched 100%)")
    return 0


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("night_json", type=Path)
    ap.add_argument("--url", default=None, help="Optional live server base URL")
    args = ap.parse_args()
    raise SystemExit(asyncio.run(replay(args.night_json, args.url)))


if __name__ == "__main__":
    main()
