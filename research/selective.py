"""Recompute risk, coverage and paired uncertainty from compact v4 predictions."""

import hashlib
import json
import math
import random
from statistics import fmean

from .assets import ROOT, sha

PLAN = json.loads((ROOT / "research/selective_protocol.json").read_text())
GRID = PLAN["threshold_ppm"]
N = PLAN["families_per_group"]
LANGS = PLAN["languages"]
NEVER = 1000001
BUNDLE = ROOT / "evidence/selective.json"


def require(ok, message):
    if not ok:
        raise ValueError(message)


def validate(rows, expected=N):
    """One row per family. Each slot is null or [supported, raw ppm, scaled ppm]."""
    require(type(rows) is dict and set(rows) == set(LANGS), "Missing language")
    for block in rows.values():
        require(type(block) is list and len(block) == expected, "Wrong family count")
        for row in block:
            require(
                type(row) is list and len(row) == 4, "Missing retrieval or condition"
            )
            for i, item in enumerate(row):
                if item is None:
                    require(i % 2 == 0, "Empty dense prediction")
                    continue
                require(
                    type(item) is list
                    and len(item) == 3
                    and all(type(x) is int for x in item)
                    and item[0] in (0, 1)
                    and (i < 2 or item[0] == 0)
                    and all(0 <= p <= 1000000 for p in item[1:]),
                    "Invalid outcome or confidence",
                )


def pair(row, retrieval, threshold):
    intact, missing = row[retrieval], row[retrieval + 2]
    a = int(intact is not None and intact[2] >= threshold)
    b = int(missing is not None and missing[2] >= threshold)
    return a, int(a and intact[0]), b


def metrics(block, retrieval, threshold):
    n = len(block)
    require(n and type(threshold) is int and 0 <= threshold <= NEVER, "Invalid policy")
    answers, correct, wrong = map(
        sum, zip(*(pair(r, retrieval, threshold) for r in block))
    )
    return {
        "n": n,
        "intact_answers": answers,
        "intact_correct": correct,
        "intact_wrong": answers - correct,
        "removed_quotes": wrong,
        "success": correct + n - wrong,
        "quotes": answers + wrong,
        "error_given_quote": (answers + wrong - correct) / (answers + wrong)
        if answers + wrong
        else None,
    }


def choose(rows):
    validate(rows)
    scores = []
    for t in GRID:
        parts = [metrics(rows[l], r, t) for l in LANGS for r in (0, 1)]
        if all(p["intact_answers"] * 5 >= 4 * N for p in parts):
            scores.append((sum(p["success"] for p in parts), -t))
    require(scores, "No feasible threshold")
    return -max(scores)[1]


def calibration(block, ret, col):
    pred = [r[i] for r in block for i in (ret, ret + 2) if r[i] is not None]
    bins = [[0, 0, 0] for _ in range(10)]
    errors = 0
    for record in pred:
        y, p = record[0], record[col]
        slot = bins[min(p // 100000, 9)]
        slot[0] += 1
        slot[1] += p
        slot[2] += y
        errors += (p - 1000000 * y) ** 2
    return {
        "n": len(pred),
        "brier": errors / (len(pred) * 10**12) if pred else None,
        "bins_n_sum_ppm_correct": bins,
    }


def effects(block, t):
    cells = {
        str(r) + str(j): metrics(block, r, cut)
        for r in (0, 1)
        for j, cut in enumerate((0, t))
    }
    a, b, c, d = (cells[k]["success"] for k in ("00", "10", "01", "11"))
    loss = cells["10"]["intact_correct"] - cells["11"]["intact_correct"]
    saved = cells["10"]["removed_quotes"] - cells["11"]["removed_quotes"]
    return {
        "cells": cells,
        "search": b - a,
        "policy": c - a,
        "interaction": d - b - c + a,
        "total": d - a,
        "search_with_policy": d - c,
        "policy_with_dense": d - b,
        "lost_correct": loss,
        "removed_quotes_prevented": saved,
        "break_even": loss / (loss + saved) if loss + saved else None,
        "fixed": metrics(block, 1, 500000),
        "never": metrics(block, 1, NEVER),
        "calibration": {
            str(r): {
                label: calibration(block, r, i)
                for i, label in [(1, "raw"), (2, "scaled")]
            }
            for r in (0, 1)
        },
    }


def bounds(rows, t):
    """Resample intact/withdrawn pairs together, separately within each language."""
    validate(rows)
    rng = random.Random(PLAN["seed"])
    draws = PLAN["draws"]
    tail = math.floor(draws * PLAN["alpha"] / (2 * 5))
    samples = {}
    for lang in LANGS:
        obs = []
        for row in rows[lang]:
            a, b, c = pair(row, 1, t)
            _, y, w = pair(row, 1, 0)
            obs.append((b - c - y + w, a))
        obs.sort()
        deltas = []
        coverage = []
        for _ in range(draws):
            d, v = map(sum, zip(*rng.choices(obs, k=N)))
            deltas.append(d / (2 * N))
            coverage.append(v / N)
        samples[lang] = deltas
        samples[lang + "_coverage"] = coverage
    samples["macro"] = [
        (a + b) / 2 for a, b in zip(samples["en"], samples["sw"], strict=True)
    ]
    intervals = {}
    for key, series in samples.items():
        series.sort()
        intervals[key] = [series[tail], series[-tail - 1]]
    return intervals


def screen(intervals):
    if type(intervals) is not dict or set(intervals) != {
        "sw",
        "en",
        "macro",
        "sw_coverage",
        "en_coverage",
    }:
        return "INVALID"
    failed = uncertain = False
    for name, bound in intervals.items():
        coverage = name.endswith("_coverage")
        if (
            type(bound) is not list
            or len(bound) != 2
            or any(type(x) not in (int, float) or not math.isfinite(x) for x in bound)
            or not (0 if coverage else -1) <= bound[0] <= bound[1] <= 1
        ):
            return "INVALID"
        lo, hi = bound
        if lo == hi:
            uncertain = True
        elif coverage:
            failed |= hi < 0.75
            uncertain |= lo < 0.75
        else:
            failed |= hi <= 0
            uncertain |= lo <= 0
    return "FAIL" if failed else "HOLD" if uncertain else "PASS"


def summarize(rows, t):
    validate(rows)
    require(type(t) is int and t in GRID, "Threshold not in protocol")
    estimates = {lang: effects(rows[lang], t) for lang in LANGS}
    intervals = bounds(rows, t)
    return {
        "threshold_ppm": t,
        "languages": estimates,
        "bounds": intervals,
        "macro_delta": fmean(
            x["policy_with_dense"] / (2 * N) for x in estimates.values()
        ),
        "diagnostic": screen(intervals),
        "production": "HOLD",
    }


def hashes():
    names = (
        "selective_protocol.json",
        "selective_run.py",
        "selective_fit.py",
        "selective_audit.py",
        "selective.py",
        "selective.sql",
        "assets.py",
        "assets.json",
        "field_assets.json",
        "models.py",
        "field_qa.py",
        "retrieval.py",
    )
    paths = ["research/" + p for p in names] + [
        "requirements-field.txt",
        "requirements-research.txt",
        "evidence/selective.json",
    ]
    return {p: sha(ROOT / p) for p in paths}


def verified():
    require(
        hashes() == json.loads((ROOT / "evidence/selective-manifest.json").read_text()),
        "Selective snapshot or source changed",
    )
    bundle = json.loads(BUNDLE.read_text())
    require(bundle["version"] == PLAN["version"], "Wrong protocol")
    t = choose(bundle["tune"])
    lock = bundle["recipe"]
    lock_bytes = (
        json.dumps(lock, sort_keys=True, indent=2, allow_nan=False) + "\n"
    ).encode()
    require(
        lock["protocol"] == sha(ROOT / "research/selective_protocol.json")
        and lock["threshold_ppm"] == t
        and hashlib.sha256(lock_bytes).hexdigest() == bundle["lock"],
        "Invalid selection lock",
    )
    result = summarize(bundle["challenge"], t)
    require(result == bundle["summary"], "Selective results disagree")
    from .selective_audit import recount

    recount(bundle["challenge"], result)
    return bundle


if __name__ == "__main__":
    try:
        summary = verified()["summary"]
        print("PASS · selective evidence verified")
        print(
            json.dumps({k: v for k, v in summary.items() if k != "languages"}, indent=2)
        )
    except (OSError, ValueError, KeyError, IndexError, TypeError) as err:
        print("INVALID", err)
        raise SystemExit(3)
