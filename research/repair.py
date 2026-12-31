"""Audit published reader outcomes and verify exported queues, without models or downloads."""

import argparse
import json
import math
import random
import re
import sqlite3
from collections import defaultdict
from contextlib import closing
from pathlib import Path

from kipimo.audit import unique

from .afriqa import verified as previous
from .afriqa_run import require
from .assets import ROOT, sha
from .repair_run import lock

HISTORY = ROOT / "evidence/reader-repair.json"
MANIFEST = ROOT / "evidence/reader-repair-manifest.json"
CELLS = ("00", "10", "01", "11")
FILTERS = ("loss", "gain", "kept", "miss", "prior", "all")


def chrf(stats):
    """Reconstruct corpus chrF2++ from clipped match totals, without SacreBLEU."""
    require(type(stats) is list and len(stats) == 8, "Missing n-gram orders")
    p = r = n = 0
    for counts in stats:
        require(
            type(counts) is list
            and len(counts) == 3
            and all(type(x) is int and x >= 0 for x in counts),
            "Invalid n-gram totals",
        )
        h, t, m = counts
        require(m <= min(h, t), "Impossible n-gram matches")
        if h and t:
            p += m / h
            r += m / t
            n += 1
    return round(500 * p * r / (n * (4 * p + r)), 6) if p and r else 0.0


def dev_summary(dev):
    plan = lock()["dev"]
    rows = dev["checks"]
    ids = set()
    for item in rows:
        i, a, q = item
        require(
            type(i) is int and i not in ids and 0 <= i < plan["raw"],
            "Duplicate or invalid development ID",
        )
        ids.add(i)
        require(
            all(re.fullmatch("--|[01]{2}", s) for s in [a, q]), "Invalid proxy pair"
        )
    require(len(rows) == plan["kept"], "Incomplete development set")
    out = {"kept": len(rows), "excluded": plan["raw"] - len(rows)}
    for k, j in (("anchors", 1), ("question_word", 2)):
        pairs = [item[j] for item in rows if item[j] != "--"]
        out[k] = {
            "eligible": len(pairs),
            "opus": sum(p[0] == "1" for p in pairs),
            "nllb": sum(p[1] == "1" for p in pairs),
            "gains": pairs.count("01"),
            "losses": pairs.count("10"),
        }
    out["chrf"] = {k: chrf(dev[k]) for k in ("opus", "nllb")}
    return out


def validate(rows, prior):
    plan = lock()["replay"]
    require(
        type(rows) is list and len(rows) == len(prior) == plan["rows"],
        "Incomplete replay",
    )
    original = {r["id"]: r for r in prior}
    observed = set()
    for r in rows:
        require(
            type(r) is dict
            and set(r) == {"id", "group", "original", "label", "cells", "shape"},
            "Unexpected replay fields",
        )
        i = r["id"]
        require(
            type(i) is int and i not in observed and i in original,
            "Duplicate or unknown replay ID",
        )
        observed.add(i)
        old = original[i]
        codes = r["cells"]
        require(
            isinstance(codes, str) and re.fullmatch("[YSD?]{4}", codes),
            "Missing or invalid reader cell",
        )
        require(
            type(r["group"]) is int
            and r["group"] == old["group"]
            and r["label"] == old["label"]
            and r["original"] == old["e5"][0]
            and codes[0] == old["e5"][2],
            "Frozen baseline changed",
        )
        allowed = "YS" if codes[0] in "YS" else codes[0]
        require(
            all(ch in allowed for ch in codes), "Reader changed its source or label"
        )
        require(
            type(r["shape"]) is str
            and len(r["shape"]) == 4
            and all(
                x in ("FLPX" if y == "S" else y)
                for x, y in zip(r["shape"], codes, strict=True)
            ),
            "Inconsistent span description",
        )
    require(len({r["group"] for r in rows}) == plan["families"], "Broken families")


def compare(rows, base, target):
    pairs = [
        (
            (r["original"] if base == -1 else r["cells"][base]) == "Y",
            r["cells"][target] == "Y",
        )
        for r in rows
    ]
    wins = sum(b and not a for a, b in pairs)
    lost = sum(a and not b for a, b in pairs)
    return {
        "before": sum(a for a, _ in pairs),
        "after": sum(b for _, b in pairs),
        "gains": wins,
        "losses": lost,
        "delta": wins - lost,
        "decision": "BLOCK" if lost else "HOLD",
    }


def effects(rows):
    a, b, c, d = [sum(r["cells"][i] == "Y" for r in rows) for i in range(4)]
    return {
        "translator": b - a,
        "append": c - a,
        "interaction": d - b - c + a,
        "total": d - a,
        "translator_after_append": d - c,
        "append_after_translator": d - b,
    }


def intervals(rows, draws=None):
    """One draw samples whole families for all contrasts, preserving the pairing."""
    plan = lock()["replay"]["uncertainty"]
    draws = plan["draws"] if draws is None else draws
    buckets = defaultdict(list)
    for r in rows:
        buckets[r["group"]].append(r["cells"])
    n = len(buckets)
    unit = math.lcm(*(len(v) for v in buckets.values()))
    vectors = sorted(
        tuple(
            sum((v[j] == "Y") - (v[0] == "Y") for v in block) * (unit // len(block))
            for j in (1, 2, 3)
        )
        for block in buckets.values()
    )
    rng = random.Random(plan["seed"])
    totals = [[], [], []]
    for _ in range(draws):
        for col, sample in zip(zip(*rng.choices(vectors, k=n)), totals, strict=True):
            sample.append(sum(col))
    t = math.floor(plan["alpha"] * draws / (2 * plan["comparisons"]))
    out = {}
    for name, col, sample in zip(CELLS[1:], zip(*vectors), totals, strict=True):
        sample.sort()
        lo, hi = sample[t] / (n * unit), sample[-1 - t] / (n * unit)
        clear = n >= plan["minimum_clusters"] and hi > lo
        out[name] = {
            "delta": sum(col) / (n * unit),
            "bounds": [lo, hi],
            "direction": "positive"
            if clear and lo > 0
            else "negative"
            if clear and hi < 0
            else "inconclusive",
        }
    return out


def recount(rows):
    """Reconcile all 20 comparisons with the same rows in read-only SQLite."""
    with closing(sqlite3.connect(":memory:")) as db:
        db.execute("CREATE TABLE cases (id INTEGER PRIMARY KEY,t TEXT)")
        db.executemany(
            "INSERT INTO cases VALUES (?,?)",
            [(r["id"], r["original"] + r["cells"]) for r in rows],
        )
        db.execute("PRAGMA query_only=ON")
        for a in range(-1, 4):
            for b in range(4):
                vals = db.execute(
                    """WITH paired AS (SELECT substr(t,?,1)='Y' AS x, substr(t,?,1)='Y' AS y FROM cases)
                    SELECT sum(x),sum(y),sum(y AND NOT x),sum(x AND NOT y),sum(y-x) FROM paired""",
                    (a + 2, b + 2),
                ).fetchone()
                check = compare(rows, a, b)
                require(
                    tuple(
                        check[k]
                        for k in ["before", "after", "gains", "losses", "delta"]
                    )
                    == vals,
                    "Reader SQL mismatch",
                )


def summarize(payload, prior):
    plan = lock()
    require(
        payload["version"] == plan["version"]
        and re.fullmatch("[a-f0-9]{64}", payload["events_sha256"]),
        "Study version or digest changed",
    )
    rows = payload["rows"]
    validate(rows, prior["rows"])
    recount(rows)
    losses = [r for r in rows if r["original"] == "Y" and r["cells"][0] != "Y"]
    return {
        "dev": dev_summary(payload["dev"]),
        "effects": effects(rows),
        "intervals": intervals(rows),
        "vs_opus": {c: compare(rows, 0, i) for i, c in enumerate(CELLS)},
        "vs_original": {c: compare(rows, -1, i) for i, c in enumerate(CELLS)},
        "recovered": {
            c: sorted(r["id"] for r in losses if r["cells"][i] == "Y")
            for i, c in enumerate(CELLS)
        },
        "loss_shapes": {
            c: {
                k: sum(r["cells"][0] == "Y" and r["shape"][i] == k for r in rows)
                for k in "FLPX"
            }
            for i, c in enumerate(CELLS)
        },
        "production": "HOLD",
    }


def manifest():
    files = [
        "research/repair" + suffix
        for suffix in (
            ".py",
            "_run.py",
            "_audit.py",
            "_protocol.json",
            "_assets.json",
            ".sql",
        )
    ]
    files += [
        "requirements-repair.txt",
        "requirements-field.txt",
        "research/pilot.py",
        "research/pilot_protocol.json",
        "research/selective_protocol.json",
        "research/afriqa.py",
        "evidence/afriqa-manifest.json",
        "evidence/reader-repair.json",
    ]
    return {name: sha(ROOT / name) for name in files}


def verified(prior=None):
    require(
        manifest() == json.loads(MANIFEST.read_text()),
        "Reader evidence or source changed",
    )
    result = json.loads(HISTORY.read_text())
    require(
        summarize(result, prior if prior is not None else previous())
        == result["summary"],
        "Reader summary mismatch",
    )
    return result


def review(study, base, target, focus):
    require(
        base in (*CELLS, "sw") and target in CELLS and focus in FILTERS,
        "Bad reader comparison",
    )
    before = -1 if base == "sw" else CELLS.index(base)
    after = CELLS.index(target)
    rows = study["rows"]
    selected = []
    for r in rows:
        was = (r["original"] if before == -1 else r["cells"][before]) == "Y"
        now = r["cells"][after] == "Y"
        change = ("kept" if now else "loss") if was else ("gain" if now else "miss")
        former = r["original"] == "Y" and r["cells"][0] != "Y"
        if focus in ("all", change) or (focus == "prior" and former):
            selected.append(r)
    return {
        "schema": "kipimo.reader.v1",
        "events_sha256": study["events_sha256"],
        "base": base,
        "target": target,
        "filter": focus,
        "production": "HOLD",
        "cohort": compare(rows, before, after),
        "cases": selected,
    }


def confirm(study, packet):
    expected = review(study, packet["base"], packet["target"], packet["filter"])

    def canonical(item):
        return json.dumps(item, sort_keys=True, allow_nan=False)

    require(canonical(packet) == canonical(expected), "Changed review or missing cases")
    return expected["cohort"]


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    option = cli.add_mutually_exclusive_group()
    option.add_argument("--gate", choices=CELLS)
    option.add_argument("--review", type=Path)
    cli.add_argument("--base", choices=[*CELLS, "sw"])
    args = cli.parse_args()
    if args.base and not args.gate:
        cli.error("--base requires --gate")
    try:
        study = verified()
        if args.review is not None:
            with args.review.open("rb") as f:
                raw = f.read(256 * 1024 + 1)
            require(len(raw) <= 256 * 1024, "Oversize review")
            packet = json.loads(raw, object_pairs_hook=unique)
            result = confirm(study, packet)
            print("Verified", len(packet["cases"]), "shown ·", end=" ")
        elif args.gate:
            result = review(study, args.base or "00", args.gate, "all")["cohort"]
        else:
            print("PASS · reader evidence verified")
            print(json.dumps(study["summary"], indent=2))
            return 0
        print(
            result["decision"],
            result["losses"],
            "losses across all",
            len(study["rows"]),
            "questions · live HOLD",
        )
        return 2 if result["losses"] else 4
    except (
        OSError,
        ValueError,
        KeyError,
        IndexError,
        TypeError,
        RecursionError,
        sqlite3.Error,
    ) as exc:
        print("INVALID", exc)
        return 3


if __name__ == "__main__":
    raise SystemExit(main())
