"""Offline recount of the published challenges. This evidence can veto a release, never clear one."""

import argparse
import json
import math
import random
import re
import sys
from collections import Counter
from statistics import fmean

from .assets import PROTOCOL, ROOT, sha
from .field_audit import CELLS, LANGS, MODELS, P, check

BOUND_FILES = (
    "research/field_assets.json",
    "research/field_protocol.json",
    "research/protocol.json",
    "research/assets.json",
    "research/agent.py",
    "research/assets.py",
    "research/models.py",
    "research/ranking.py",
    "research/retrieval.py",
    "research/field_transit.py",
    "research/field_qa.py",
    "research/field_audit.py",
    "research/field_report.py",
    "research/departure.py",
    "evidence/ranker.json",
    "evidence/field.json",
    "requirements-field.txt",
    "requirements-research.txt",
)


def bound_files():
    return {name: sha(ROOT / name) for name in BOUND_FILES}


def contrast(articles):
    # A nibble in column order 00, 01, 10, 11 stores one matched question.
    deltas = []
    counts = Counter()
    gains = losses = 0
    for article in articles:
        check(
            isinstance(article, str) and re.fullmatch("[0-9a-f]+", article),
            "Malformed article mask",
        )
        total = 0
        for code in article:
            bits = int(code, 16)
            for bit, k in enumerate(CELLS):
                counts[k] += (bits >> (3 - bit)) & 1
            diff = (bits & 1) - (bits >> 3)
            total += diff
            gains += int(diff > 0)
            losses += int(diff < 0)
        deltas.append(total / len(article))
    check(len(deltas) > 1, "No clusters")
    # Sort by observation before resampling so changing article order cannot change bounds.
    deltas.sort()
    rng = random.Random(P["seed"])
    n = len(deltas)
    draws = sorted(sum(rng.choices(deltas, k=n)) / n for _ in range(P["draws"]))
    tail = int(P["draws"] * PROTOCOL["alpha"] / (2 * len(LANGS)))
    return dict(
        correct=dict(counts),
        questions=sum(map(len, articles)),
        articles=n,
        gains=gains,
        losses=losses,
        delta=round(fmean(deltas), 8),
        bounds=[round(draws[tail], 8), round(draws[-tail - 1], 8)],
    )


def transit_decision(transit, load):
    n = P["transit"]["pairs"]
    counts = transit["counts"]
    check(
        set(counts) == set(LANGS)
        and set(transit["swapped_wrong_source"]) == set(MODELS),
        "Missing transit slice",
    )
    totals = {m: Counter() for m in MODELS}
    for cases in counts.values():
        check(set(cases) == set(P["transit"]["cases"]), "Incomplete challenges")
        for result in cases.values():
            check(set(result) == set(MODELS), "Missing policy")
            for m, values in result.items():
                check(
                    set(values) <= {"ok", "miss", "critical"}
                    and all(type(x) is int and x >= 0 for x in values.values())
                    and sum(values.values()) == n,
                    "Broken denominator",
                )
                totals[m].update(values)
    for model, k in transit["swapped_wrong_source"].items():
        check(
            type(k) is int
            and 0
            <= k
            <= sum(v["swapped"][model].get("critical", 0) for v in counts.values()),
            "Invalid wrong-trip count",
        )
    checks = load["rounds"]
    check(len(checks) == 3 and load["workers"] == 4, "Wrong load shape")
    for r in checks:
        check(
            r["n"] == n * 8
            and all(
                type(r[k]) in (int, float) and math.isfinite(r[k])
                for k in ("p50_ms", "p95_ms", "p99_ms", "requests_per_second")
            )
            and 0 <= r["p50_ms"] <= r["p95_ms"] <= r["p99_ms"]
            and r["requests_per_second"] > 0,
            "Invalid timing evidence",
        )
    slow = max(r["p95_ms"] for r in checks) > PROTOCOL["max_p95_ms"]
    return {
        m: dict(
            ok=t["ok"],
            critical=t["critical"],
            miss=t["miss"],
            decision="BLOCK" if t["critical"] or (m == "guard" and slow) else "HOLD",
        )
        for m, t in totals.items()
    }


def summarize(bundle):
    raw = bundle["raw"]
    check(
        set(raw)
        == {"field-transit-events", "field-repeat", "field-load", "field-qa-events"}
        and all(re.fullmatch("[a-f0-9]{64}", s) for s in raw.values())
        and raw["field-repeat"] == raw["field-transit-events"],
        "Run hashes missing or inconsistent",
    )
    transit = transit_decision(bundle["transit"], bundle["load"])
    check(set(bundle["qa"]) == set(LANGS), "Missing QA language")
    qa = {}
    for lang, group in bundle["qa"].items():
        n = P["qa"]["sizes"][lang]
        check(
            sum(map(len, group["articles"])) == n
            and 0 < group["documents"] <= n
            and 0 <= group["offset_mismatch"] <= n,
            "QA denominator changed",
        )
        result = contrast(group["articles"])
        for key, c in result["correct"].items():
            check(
                c <= group["top1"][key[0]] <= n,
                "More correct answers than supported sources",
            )
        qa[lang] = result
    return dict(
        transit=transit,
        qa=qa,
        mean_delta=round(fmean(g["delta"] for g in qa.values()), 8),
        scope="Archived timetable challenge and external QA. Live approval requires separate evidence.",
    )


def verified():
    expected = json.loads((ROOT / "evidence/field-manifest.json").read_text())
    check(expected == bound_files(), "Field source or snapshot changed")
    bundle = json.loads((ROOT / "evidence/field.json").read_text())
    check(bundle["summary"] == summarize(bundle), "Published summary drift")
    return bundle


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--gate", choices=MODELS)
    args = cli.parse_args()
    try:
        data = verified()["summary"]
    except (ValueError, KeyError, TypeError, OSError, OverflowError) as exc:
        print("INVALID", exc, file=sys.stderr)
        return 3
    if args.gate:
        outcome = data["transit"][args.gate]
        print(args.gate, outcome["decision"], outcome["critical"], "critical failures")
        return {"BLOCK": 2, "HOLD": 4}[outcome["decision"]]
    print(json.dumps(data, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    sys.exit(main())
