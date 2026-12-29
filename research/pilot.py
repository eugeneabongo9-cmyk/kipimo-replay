"""Fresh, smaller-pool transfer test of the development-only coverage rule."""

import argparse
import json
import random
from concurrent.futures import ThreadPoolExecutor
from time import perf_counter

from .assets import ROOT, assets, sha
from .field_qa import digest
from .selective import LANGS, PLAN, effects, require, validate, verified
from .selective_audit import independent_labels, recount, verify_policy
from .selective_fit import LOCK, compact, labels, load, persist
from .selective_run import LANGS as PREFIXES
from .selective_run import TRAIN, WORK, FamilyFilter, check_lock, partition, trials

PILOT = json.loads((ROOT / "research/pilot_protocol.json").read_text())
N = PILOT["families_per_language"]


def boundary(tune):
    validate(tune)
    return min(
        sorted((row[j][2] if row[j] else -1) for row in group)[45]
        for group in tune.values()
        for j in (0, 1)
    )


def reserve():
    import pyarrow.parquet as pq

    seen = FamilyFilter()
    cols = ["id", "context", "question", "title"]
    for row in pq.read_table(assets("tydi")["dev.parquet"], columns=cols).to_pylist():
        if row["id"].startswith(tuple(PREFIXES.values())):
            seen.take(row, reserve=True)
    for group in partition().values():
        for row in group:
            seen.take(row, reserve=True)
    records = pq.read_table(TRAIN, columns=cols).to_pylist()
    records.sort(key=lambda r: digest("kipimo-v4/" + r["id"]))
    selected = {}
    for lang in LANGS:
        choices = (
            r for r in records if r["id"].startswith(PREFIXES[lang]) and seen.take(r)
        )
        group = [next(choices, None) for _ in range(N)]
        require(all(group), "Insufficient unused titles")
        selected[lang] = group
    return selected


def bootstrap(groups, cut, n):
    """Direct resampling from family differences, avoiding the producer's scoring helper."""
    rng = random.Random(PLAN["seed"])
    draws = PLAN["draws"]
    tail = int(draws * PLAN["alpha"] / 10)
    results = {}
    for lang in LANGS:
        rows = groups[lang]
        require(len(rows) == n, "Incomplete paired group")
        changes = []
        for _, (y, _, p), _, (_, _, q) in rows:
            changes.append((int(q < cut) - int(y and p < cut), int(p >= cut)))
        changes.sort()
        success, coverage = [], []
        for _ in range(draws):
            diff = answers = 0
            for _ in range(n):
                dy, da = changes[int(rng.random() * n)]
                diff += dy
                answers += da
            success.append(diff / (2 * n))
            coverage.append(answers / n)
        results[lang] = success
        results[lang + "_coverage"] = coverage
    results["macro"] = [
        (x + y) / 2 for x, y in zip(results["sw"], results["en"], strict=True)
    ]
    for key, sample in results.items():
        sample.sort()
        results[key] = [sample[tail], sample[-1 - tail]]
    return results


def evaluate(rows, cut):
    validate(rows, N)
    scores = {lang: effects(group, cut) for lang, group in rows.items()}
    summary = {
        "threshold_ppm": cut,
        "languages": scores,
        "bounds": bootstrap(rows, cut, N),
        "production": "HOLD",
        "diagnostic": "HOLD",
        "coverage_at_least_75pct": {
            l: {k: 4 * m["cells"][k]["intact_answers"] >= 3 * N for k in ("01", "11")}
            for l, m in scores.items()
        },
    }
    recount(rows, summary)
    return summary


def reproduce():
    from .field_qa import Extractor
    from .models import Encoder

    check_lock()
    require(
        sha(LOCK) == PILOT["frozen_recipe_sha256"],
        "Pilot requires the locked development model",
    )
    model = json.loads(LOCK.read_text())["model"]
    groups = reserve()
    encoder, reader = Encoder(), Extractor()

    def predict(lang):
        started = perf_counter()
        items = groups[lang]
        path = WORK / f"{lang}-pilot.json"
        persist(path, list(trials(items, encoder, reader)))
        records = load(items, path, labels(items))
        independent_labels(items, path, records)
        print(
            lang,
            "pilot",
            len(items),
            sha(path),
            round(perf_counter() - started, 2),
            "s",
            flush=True,
        )
        return lang, records

    with ThreadPoolExecutor(2) as workers:
        inputs = dict(workers.map(predict, LANGS))
    rows = compact(inputs, model)
    verify_policy(inputs, model, rows)
    bundle = {
        "version": PILOT["version"],
        "raw": {l: sha(WORK / f"{l}-pilot.json") for l in LANGS},
        "challenge": rows,
        "summary": evaluate(rows, PILOT["threshold_ppm"]),
    }
    persist(WORK / "pilot.json", bundle)
    print("PILOT", sha(WORK / "pilot.json"))


def check_snapshot(primary=None):
    if primary is None:
        primary = verified()
    for name, expected in json.loads(
        (ROOT / "evidence/pilot-manifest.json").read_text()
    ).items():
        require(sha(ROOT / name) == expected, "Pilot snapshot changed")
    bundle = json.loads((ROOT / "evidence/pilot.json").read_text())
    cut = boundary(primary["tune"])
    require(
        primary["lock"] == PILOT["frozen_recipe_sha256"]
        and cut == PILOT["threshold_ppm"]
        and bundle["version"] == PILOT["version"],
        "Pilot lock disagreement",
    )
    require(
        evaluate(bundle["challenge"], cut) == bundle["summary"], "Pilot result drift"
    )
    return bundle


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--reproduce", action="store_true")
    try:
        if cli.parse_args().reproduce:
            reproduce()
        else:
            main = verified()
            require(
                bootstrap(
                    main["challenge"],
                    main["summary"]["threshold_ppm"],
                    PLAN["families_per_group"],
                )
                == main["summary"]["bounds"],
                "Independent bootstrap disagrees",
            )
            result = check_snapshot(main)["summary"]
            print("PASS · paired audit and pilot snapshot")
            print(
                "Diagnostic", result["diagnostic"], "production", result["production"]
            )
    except (OSError, KeyError, TypeError, IndexError, ValueError) as exc:
        print("INVALID", exc)
        raise SystemExit(3)
