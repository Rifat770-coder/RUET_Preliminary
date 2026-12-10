"""Inspect a session's timeline, balances, holds, freezes, and metrics after replaying a Night JSON.

Usage:
  python tools/inspect_session.py docs/Night_Watch_Night_0.json
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from nightwatch.engine import Engine  # noqa: E402
from nightwatch.validation.schema import validate_event  # noqa: E402


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("night_json", type=Path)
    args = ap.parse_args()
    data = json.loads(args.night_json.read_text(encoding="utf-8"))
    engine = Engine()
    sid = None

    for d in sorted(data["deliveries"], key=lambda x: x["event"]["seq"]):
        ev = d["event"]
        sid = ev["session_id"]
        st, raw = engine.handle_sync(validate_event(ev))
        body = json.loads(raw)
        print(f"seq={ev['seq']:>2} {ev['type']:<16} status={st} decision={body.get('decision')} bal={body.get('balance_after')} rules={body.get('matched_rules')}")

    if sid:
        s = engine.registry.get(sid)
        assert s is not None
        print("\n--- Final Session State ---")
        for acc_id, acc in s.accounts.items():
            print(f"Account {acc_id}: available={acc.available}, frozen={acc.frozen}")
        print(f"Open holds total: {s.open_hold_total()} | Confirmed fraud payees: {sorted(s.confirmed_fraud)}")
        print(f"Metrics: {json.dumps(engine.metrics.snapshot())}")


if __name__ == "__main__":
    main()
