"""Offline certification of the experimental service-day snapshot, independent of live approval."""

import json
import re
from collections import Counter

from .assets import ROOT, sha
from .service_audit import require
from .service_day import CASES, PLAN, POLICIES


def summarize(report):
    n = report["groups"]
    data = report["counts"]
    require(
        type(n) is int and n > 0 and set(data) == set(PLAN["languages"]),
        "Invalid groups",
    )
    totals = {p: Counter() for p in POLICIES}
    for lang, group in data.items():
        require(set(group) == set(CASES), "Missing scenario")
        for rows in group.values():
            require(set(rows) == set(POLICIES), "Missing policy")
            for key, v in rows.items():
                require(
                    set(v) <= {"correct", "miss", "unsafe"}
                    and all(type(x) is int and x >= 0 for x in v.values())
                    and sum(v.values()) == n,
                    "Bad slice totals",
                )
                totals[key].update(v)
    combined = {
        k: {c: v[c] for c in ("correct", "miss", "unsafe")} for k, v in totals.items()
    }
    canonical = all(
        lang["canonical"]["v3"].get("correct") == n for lang in data.values()
    )
    return {
        "total": len(CASES) * n * len(data),
        "scores": combined,
        "offline": "PASS" if canonical and not totals["v3"]["unsafe"] else "BLOCK",
        "live": "HOLD",
    }


def files():
    paths = (
        "research/service_protocol.json",
        "research/boundaries.py",
        "evidence/boundaries.json",
        "research/service_day.py",
        "research/service_audit.py",
        "research/service_report.py",
        "research/training_replay.py",
        "research/scenarios.py",
        "kipimo/service.py",
        "kipimo/service.json",
        "evidence/service-day.json",
        "evidence/training.json",
        "evidence/train-en.json",
        "evidence/train-sw.json",
    )
    return {path: sha(ROOT / path) for path in paths}


def verified():
    require(
        files() == json.loads((ROOT / "evidence/service-manifest.json").read_text()),
        "Service evidence changed",
    )
    report = json.loads((ROOT / "evidence/service-day.json").read_text())
    require(
        re.fullmatch("[0-9a-f]{64}", report["events_sha256"])
        and summarize(report) == report["summary"],
        "Service summary drift",
    )
    boundary = json.loads((ROOT / "evidence/boundaries.json").read_text())
    counts = boundary["counts"]
    require(
        boundary["total"]
        == sum(counts.get(k, 0) for k in ("after", "ambiguous", "no_later_service"))
        and 0 <= counts.get("next_day", 0) <= counts["after"],
        "Boundary totals drift",
    )
    return {**report, "boundary": boundary}


if __name__ == "__main__":
    try:
        result = verified()["summary"]
        print(json.dumps(result, indent=2))
        if result["offline"] != "PASS":
            raise SystemExit(2)
    except (KeyError, TypeError, ValueError, OSError) as exc:
        print("INVALID", exc)
        raise SystemExit(3)
