"""Offline audit and strict loss gate for the paired AfriQA transfer experiment."""

import argparse
import json
import math
import random
import re
import sqlite3
from collections import Counter, defaultdict
from contextlib import closing
from statistics import fmean

from .afriqa_run import CONFIG, LOCKS, require
from .assets import ROOT, sha

PLAN = json.loads(CONFIG.read_text())
HISTORY = ROOT / "evidence/afriqa.json"
MANIFEST = ROOT / "evidence/afriqa-manifest.json"
ARMS = {"mt": (0, 1, 2, 3), "human": (0, 4, 5, 6)}
CELLS = ("00", "10", "01", "11")
ENGINES = ("e5", "bm25")
CONTRASTS = ("01-00", "11-00", "01-11")


def validate(rows):
    sample = PLAN["sample"]
    require(
        type(rows) is list and len(rows) == sample["rows"], "Incomplete AfriQA cohort"
    )
    groups = defaultdict(list)
    ids = set()
    quality = Counter()
    for r in rows:
        require(
            type(r) is dict
            and set(r) == {"id", "group", "label", "cap", "empty", *ENGINES},
            "Bad row fields",
        )
        i, g = r["id"], r["group"]
        require(
            type(i) is type(g) is int and 0 <= g <= i and i not in ids,
            "Duplicate or invalid AfriQA ID",
        )
        ids.add(i)
        groups[g].append(i)
        require(
            type(r["cap"]) is type(r["empty"]) is bool
            and r["label"] in ("absent", "exact", "moved"),
            "Bad flags",
        )
        quality[r["label"]] += 1
        for engine in ENGINES:
            y = r[engine]
            require(
                type(y) is str and re.fullmatch(r"[YSDN?]{7}", y), "Malformed cell code"
            )
            hit = "?" if r["label"] == "absent" else "YS"
            require(all(x in "DN" + hit for x in y), "Impossible supported answer")
            # Every reader of a given retrieval either sees the target or
            # shares exactly the same wrong or missing document.
            for cols in ((0, 2, 5), (1, 3), (4, 6)):
                require(
                    len({1 if y[j] in hit else y[j] for j in cols}) == 1,
                    "Unpaired reader evidence",
                )
            if engine == "e5":
                require(
                    "N" not in y[0] + y[2] + y[4:] and ("N" in y) == r["empty"],
                    "Missing dense retrieval",
                )
            if r["empty"]:
                require(y[1] == y[3] == "N" and y[2] != "Y", "Empty translation scored")
    require(
        all(k == min(v) for k, v in groups.items()), "Missing cluster representative"
    )
    require(
        quality["exact"] == sample["offset_matches"]
        and len(rows) - quality["absent"] == sample["extractable"],
        "Label counts changed",
    )


def describe(words):
    """First digit changes search. Second digit changes the question sent to the reader."""
    require(words, "Missing observations")
    counts = {}
    for cell, values in zip(CELLS, zip(*words, strict=True), strict=True):
        errors = Counter(values)
        counts[cell] = {
            "correct": errors["Y"],
            "source_hits": errors["Y"] + errors["S"] + errors["?"],
            "no_hit": errors["N"],
            "wrong_source": errors["D"],
            "span_miss": errors["S"],
            "reference_gap": errors["?"],
            "gains": sum(w[0] != "Y" and v == "Y" for w, v in zip(words, values)),
            "losses": sum(w[0] == "Y" and v != "Y" for w, v in zip(words, values)),
        }
    a, b, c, d = [counts[k]["correct"] for k in CELLS]
    return {
        "n": len(words),
        "cells": counts,
        "effects": {
            "search": b - a,
            "reader": c - a,
            "interaction": d - b - c + a,
            "total": d - a,
            "search_after_reader": d - c,
            "reader_after_search": d - b,
        },
    }


def intervals(rows):
    """Preserve every within-family pairing. Integer ticks avoid rounding drift."""
    groups = defaultdict(list)
    for r in rows:
        groups[r["group"]].append(r["e5"])
    n = len(groups)
    tick = math.lcm(*(len(v) for v in groups.values()))
    vectors = []
    for block in groups.values():
        a, c, d = [sum(w[i] == "Y" for w in block) for i in (0, 2, 3)]
        vectors.append(tuple(x * (tick // len(block)) for x in (c - a, d - a, c - d)))
    vectors.sort()
    plan = PLAN["uncertainty"]
    draws = plan["draws"]
    tail = math.floor(draws * plan["alpha"] / (2 * plan["comparisons"]))
    rng = random.Random(plan["seed"])
    samples = [[], [], []]
    for _ in range(draws):
        for acc, col in zip(samples, zip(*rng.choices(vectors, k=n))):
            acc.append(sum(col))
    out = {}
    for name, point, sample in zip(CONTRASTS, zip(*vectors), samples, strict=True):
        sample.sort()
        lo, hi = sample[tail] / (n * tick), sample[-1 - tail] / (n * tick)
        clear = n >= plan["minimum_clusters"] and lo != hi
        out[name] = {
            "delta": fmean(point) / tick,
            "bounds": [lo, hi],
            "direction": "positive"
            if clear and lo > 0
            else "negative"
            if clear and hi < 0
            else "inconclusive",
        }
    return out


def recount(rows, summary):
    """Reconstruct cohort counts from individual flags in SQL, independent of describe()."""
    with closing(sqlite3.connect(":memory:")) as db:
        db.execute(
            "CREATE TABLE data (id INTEGER PRIMARY KEY,label TEXT,e5 TEXT,bm25 TEXT)"
        )
        db.executemany("INSERT INTO data VALUES (:id,:label,:e5,:bm25)", rows)
        db.execute("PRAGMA query_only=ON")
        for engine in ENGINES:
            for name, positions in [("mt", [1, 2, 3, 4]), ("human", [1, 5, 6, 7])]:
                for scope in ("all", "extractable"):
                    group = summary[scope][engine][name]
                    cells = group["cells"]
                    for pos, cell in zip(
                        positions, ("00", "10", "01", "11"), strict=True
                    ):
                        result = db.execute(
                            f"""WITH codes AS (
                            SELECT substr({engine},1,1) AS control, substr({engine},?,1) AS x
                            FROM data WHERE ?='all' OR label!='absent')
                            SELECT COUNT(*),SUM(x='Y'), SUM(x NOT IN ('N','D')),
                            SUM(x='N'),SUM(x='D'),SUM(x='S'),SUM(x='?'),
                            SUM(x='Y' AND control!='Y'),SUM(x!='Y' AND control='Y') FROM codes""",
                            (pos, scope),
                        ).fetchone()
                        require(
                            result
                            == (
                                group["n"],
                                *(
                                    cells[cell][k]
                                    for k in (
                                        "correct",
                                        "source_hits",
                                        "no_hit",
                                        "wrong_source",
                                        "span_miss",
                                        "reference_gap",
                                        "gains",
                                        "losses",
                                    )
                                ),
                            ),
                            "AfriQA SQL recount differs",
                        )
                    e = group["effects"]
                    require(
                        e["total"]
                        == e["search"] + e["reader"] + e["interaction"]
                        == cells["11"]["gains"] - cells["11"]["losses"],
                        "Unbalanced effects",
                    )


def summarize(rows):
    validate(rows)
    result = {
        "families": len({r["group"] for r in rows}),
        "capped": sum(r["cap"] for r in rows),
        "empty": sum(r["empty"] for r in rows),
        "intervals": intervals(rows),
        "production": "HOLD",
    }
    for scope in ("all", "extractable"):
        eligible = [r for r in rows if scope == "all" or r["label"] != "absent"]
        result[scope] = {
            k: {
                arm: describe(["".join(r[k][j] for j in pos) for r in eligible])
                for arm, pos in ARMS.items()
            }
            for k in ENGINES
        }
    recount(rows, result)
    return result


def manifest():
    files = [
        "research/" + x
        for x in (
            "afriqa.py",
            "afriqa_run.py",
            "afriqa_audit.py",
            "afriqa.sql",
            "afriqa_assets.json",
            "afriqa_protocol.json",
            "models.py",
            "field_qa.py",
            "selective_run.py",
            "retrieval.py",
            "assets.py",
            "assets.json",
            "field_assets.json",
        )
    ]
    files += [
        "requirements-research.txt",
        "requirements-afriqa.txt",
        "evidence/afriqa.json",
        "evidence/afriqa-overlap.json",
        "research/afriqa_overlap.py",
    ]
    return {name: sha(ROOT / name) for name in files}


def verified():
    require(all(sha(p) == s for p, s in LOCKS.items()), "AfriQA protocol drift")
    require(
        manifest() == json.loads(MANIFEST.read_text()),
        "AfriQA snapshot or source changed",
    )
    bundle = json.loads(HISTORY.read_text())
    require(
        bundle["version"] == PLAN["version"]
        and re.fullmatch("[0-9a-f]{64}", bundle["events_sha256"]),
        "Wrong version or event digest",
    )
    require(summarize(bundle["rows"]) == bundle["summary"], "AfriQA summary drift")
    return bundle


def decision(cells, cell):
    return "BLOCK" if cells[cell]["losses"] else "HOLD"


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--engine", choices=ENGINES, default="e5")
    cli.add_argument(
        "--gate",
        choices=["10", "01", "11"],
        help="Strict machine translation replacement",
    )
    args = cli.parse_args()
    try:
        result = verified()["summary"]
        cells = result["all"][args.engine]["mt"]["cells"]
        if args.gate:
            outcome = decision(cells, args.gate)
            print(args.engine, args.gate, outcome, cells[args.gate]["losses"], "losses")
            return 2 if outcome == "BLOCK" else 4
        print("PASS · AfriQA paired evidence verified")
        print(
            json.dumps(
                {
                    "engine": args.engine,
                    "machine": cells,
                    "production": result["production"],
                },
                indent=2,
            )
        )
        return 0
    except (OSError, ValueError, TypeError, KeyError, IndexError, sqlite3.Error) as exc:
        print("INVALID", exc)
        return 3


if __name__ == "__main__":
    raise SystemExit(main())
