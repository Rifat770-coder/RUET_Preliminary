"""Inspect rule compilation: prints canonical AST, facts read, unknown facts, and AST hash.

Usage:
  python tools/inspect_rules.py docs/Night_Watch_Night_0.json
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from nightwatch.model.events import Ruleset  # noqa: E402
from nightwatch.rules.compiler import RuleCompiler, ast_canonical_hash  # noqa: E402


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("night_json", type=Path)
    args = ap.parse_args()
    data = json.loads(args.night_json.read_text(encoding="utf-8"))
    compiler = RuleCompiler()

    for d in data["deliveries"]:
        ev = d["event"]
        raw_rs = None
        if ev["type"] == "SESSION_START":
            raw_rs = ev["config"]["rules"]
        elif ev["type"] == "RULES_UPDATE":
            raw_rs = ev["rules"]
        if raw_rs is None:
            continue
        rs = Ruleset.model_validate(raw_rs)
        compiled = compiler.compile(rs)
        print(f"=== seq={ev['seq']} {ev['type']} version={rs.version} hash={ast_canonical_hash(compiled)[:16]} ===")
        print(f"facts_read: {list(compiled.facts_read)}")
        for spec in rs.rules:
            insp = compiler.inspect(spec)
            print(json.dumps(insp.ast_dict, indent=2, ensure_ascii=False))
            if insp.unknown_facts:
                print(f"  WARNING unknown_facts: {list(insp.unknown_facts)}")


if __name__ == "__main__":
    main()
