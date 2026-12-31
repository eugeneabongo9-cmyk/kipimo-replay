"""Freeze new predictions and three label-free priority lists before opening answers."""

import argparse
import json
from concurrent.futures import ThreadPoolExecutor
from time import perf_counter

from .afriqa_run import persist, require
from .assets import OUT, sha, write_json
from .field_qa import data, digest, retrieve
from .pilot import reserve
from .priority import MODES, kind, order, protocol
from .repair import verified
from .repair_run import WORK as READER
from .repair_run import prepare, select
from .selective_run import TRAIN, FamilyFilter, partition, read_features

WORK = OUT / "priority"
BLIND = WORK / "predictions.json"
FROZEN = WORK / "queues.json"


def screen(archive):
    """Load text columns only. Reserve both sides of each previous translation."""
    import pyarrow.parquet as pq

    plan = protocol()
    seen = FamilyFilter()
    groups = [*(v for _, v in data()), *partition().values(), *reserve().values()]
    require(sum(map(len, groups)) == 2889, "Prior study count changed")
    for group in groups:
        for r in group:
            seen.take(r, reserve=True)
    for r in archive:
        for k in ("question_lang", "question_translated"):
            seen.take(
                {"title": r["title"] or "", "context": r["context"], "question": r[k]},
                reserve=True,
            )
    for r in select(archive):
        for k in ("question", "translated_question"):
            seen.take({"title": "", "context": "", "question": r[k]}, reserve=True)
    rows = pq.read_table(
        TRAIN, columns=["id", "title", "context", "question"]
    ).to_pylist()
    english = sorted(
        (r for r in rows if r["id"].startswith("english-")),
        key=lambda r: digest("kipimo-v7/" + r["id"]),
    )
    n = plan["cohorts"]["search"]["n"]
    chosen = []
    for row in english:
        if seen.take(row):
            chosen.append(row)
            if len(chosen) == n:
                break
    require(len({r["id"] for r in chosen}) == n, "Insufficient disjoint cases")
    return chosen


def inputs():
    study = verified()
    require(
        sha(READER / "events.json") == study["events_sha256"], "Wrong reader events"
    )
    raw = json.loads((READER / "events.json").read_text(encoding="utf8"))["replay"]
    archive = prepare()
    return raw, archive, screen(archive)


def tasks(raw, archive, english):
    from .models import Encoder

    passage = {digest(r["context"]): r["context"] for r in english}
    questions = [r["question"] for r in english]
    require(len(passage) == len(questions), "Nonunique corpus")
    ranked = retrieve(Encoder(), questions, passage)
    search = [
        [(q, src) for src in pair] for q, pair in zip(questions, ranked, strict=True)
    ]
    items = [[(r[m], r["src"]) for m in ("opus", "nllb")] for r in raw]
    docs = {digest(r["context"]): r["context"] for r in archive}
    return {"search": (passage, search), "reader": (docs, items)}


def predict_pair(reader, docs, pair):
    cache = {}
    arms = []
    for q, src in pair:
        require(src in docs and q, "Missing source or question")
        if (q, src) not in cache:
            span, features = read_features(reader, q, docs[src])
            cache[q, src] = {
                "source": src,
                "span": span,
                "margin": round(1_000_000 * features[1]),
            }
        arms.append(cache[q, src])
    return arms, len(cache)


def signal(i, arms, docs):
    responses = []
    for item in arms:
        src = item["source"]
        left, right = item["span"]
        responses.append((src, docs[src][left:right]))
    return {
        "id": i,
        "old": arms[0]["margin"],
        "new": arms[1]["margin"],
        "change": kind(*responses),
    }


def predict():
    import resource

    from .field_qa import Extractor

    plan = protocol()
    raw, archive, english = inputs()
    started = perf_counter()
    job = tasks(raw, archive, english)
    reader = Extractor()
    times = {"setup_and_search": round(perf_counter() - started, 3)}
    events = {"english_ids": [r["id"] for r in english]}
    frozen = {"version": plan["version"]}
    for name, (docs, items) in job.items():
        require(len(items) == plan["cohorts"][name]["n"], "Bad sample size")
        start = perf_counter()
        with ThreadPoolExecutor(max_workers=2) as workers:
            pairs = list(
                workers.map(
                    lambda pair, docs=docs: predict_pair(reader, docs, pair), items
                )
            )
        events[name] = [arms for arms, _ in pairs]
        signals = [signal(i, arms, docs) for i, arms in enumerate(events[name])]
        frozen[name] = {k: order(signals, k) for k in MODES}
        times[name] = {
            "seconds": round(perf_counter() - start, 3),
            "calls": sum(c for _, c in pairs),
        }
        print(
            name,
            len(items),
            "rows",
            len(frozen[name]["drop"]),
            "changed",
            times[name],
            flush=True,
        )
    persist(BLIND, events)
    frozen["predictions_sha256"] = sha(BLIND)
    persist(FROZEN, frozen)
    times["elapsed"] = round(perf_counter() - started, 3)
    times["peak_rss_kib_linux"] = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    write_json(WORK / "timing.json", times)
    print("Queues frozen", sha(FROZEN), times, flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=["predict", "audit", "local"])
    stage = parser.parse_args().stage
    if stage == "predict":
        predict()
    else:
        from .priority_audit import audit

        audit(local=stage == "local")


if __name__ == "__main__":
    main()
