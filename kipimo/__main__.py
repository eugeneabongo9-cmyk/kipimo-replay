"""Reproduce both controls, or run the regression gate for one variant."""

import argparse
import json
import sqlite3
import sys

from .audit import audit
from .replay import ROOT, run


def save(variant):
    output = ROOT / "build"
    output.mkdir(exist_ok=True)
    path = output / f"{variant}.json"
    payload = run(variant)
    audit(payload, variant)
    path.write_text(
        json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf8"
    )
    print(f"{variant}  {payload['decision']}  |  build/{path.name}")
    print("          00   10   01   11   total change")
    for lang, count in payload["counts"].items():
        delta = count["11"] - count["00"]
        print(
            f"{lang:>6}  "
            + "".join(f"{count[c]:4} " for c in ("00", "10", "01", "11"))
            + f"    {delta:+}"
        )
    return payload


def main():
    p = argparse.ArgumentParser(description=__doc__)
    commands = p.add_subparsers(dest="command", required=True)
    commands.add_parser("demo")
    gate = commands.add_parser("gate")
    gate.add_argument("variant", choices=("candidate", "repair"))
    args = p.parse_args()
    try:
        if args.command == "gate":
            return 2 if save(args.variant)["decision"] == "BLOCK_FIXTURE" else 0
        bad, fix = save("candidate"), save("repair")
        from .report import render

        render(bad, fix, ROOT / "build" / "replay.html")
        print(
            "Open build/replay.html. Controls rerun locally. Field trials use audited snapshots."
        )
        return 0
    except (KeyError, TypeError, ValueError, IndexError, sqlite3.Error, OSError) as exc:
        print(f"INVALID: {exc}", file=sys.stderr)
        return 3


if __name__ == "__main__":
    raise SystemExit(main())
