"""Collect blind v4 retrieval and span features. Keep question text and raw runs local."""

import argparse
import json
import math
import os
import re
import resource
import tempfile
import unicodedata
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from time import perf_counter

from .assets import CACHE, OUT, ROOT, assets, check, sha, write_json
from .field_qa import best_span, digest
from .retrieval import BM25

PLAN_PATH = ROOT / "research/selective_protocol.json"
PLAN = json.loads(PLAN_PATH.read_text())
TRAIN = CACHE / "field/train.parquet"
WORK = OUT / "selective"
LANGS = {"sw": "swahili-", "en": "english-"}


def require(ok, msg):
    if not ok:
        raise ValueError(msg)


def fetch_train():
    spec = PLAN["training_asset"]
    if not TRAIN.exists():
        TRAIN.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(dir=TRAIN.parent, delete=False) as temp:
            try:
                with urllib.request.urlopen(spec["url"], timeout=90) as response:
                    while chunk := response.read(1048576):
                        temp.write(chunk)
                        require(temp.tell() <= spec["bytes"], "Oversize corpus")
                temp.close()
                check(Path(temp.name), spec)
                os.replace(temp.name, TRAIN)
            finally:
                if os.path.exists(temp.name):
                    os.unlink(temp.name)
    check(TRAIN, spec)


def norm(text):
    return " ".join(
        re.findall(r"[^\W_]+", unicodedata.normalize("NFKC", text).casefold())
    )


class FamilyFilter:
    def __init__(self):
        self.seen = [set(), set(), set()]
        self.previous = []

    def take(self, row, reserve=False):
        values = [norm(row[k]) for k in ("title", "question", "context")]
        words = set(values[1].split())
        if not reserve:
            if any(not x or x in s for x, s in zip(values, self.seen)):
                return False
            # Jaccard >= 4/5 iff 9 times the intersection >= 4 times summed lengths.
            if any(
                9 * len(words & x) >= 4 * (len(words) + len(x)) for x in self.previous
            ):
                return False
        for value, store in zip(values, self.seen):
            store.add(value)
        self.previous.append(words)
        return True


def partition():
    import pyarrow.parquet as pq

    check(TRAIN, PLAN["training_asset"])
    retired = assets("tydi")["dev.parquet"]
    cols = ["id", "title", "question", "context"]
    seen = FamilyFilter()
    for r in pq.read_table(retired, columns=cols).to_pylist():
        if r["id"].startswith(tuple(LANGS.values())):
            seen.take(r, reserve=True)
    rows = pq.read_table(TRAIN, columns=cols).to_pylist()
    groups = {}
    for lang in PLAN["languages"]:
        candidates = [r for r in rows if r["id"].startswith(LANGS[lang])]
        candidates.sort(key=lambda r: digest("kipimo-v4/" + r["id"]))
        selected = (r for r in candidates if seen.take(r))
        for split in PLAN["splits"]:
            group = [next(selected, None) for _ in range(PLAN["families_per_group"])]
            require(all(group), "Insufficient clean families")
            groups[lang, split] = group
    ids = [r["id"] for g in groups.values() for r in g]
    require(len(ids) == len(set(ids)), "Duplicate family")
    return groups


def candidates(order, excluded):
    return [item for item in order if item[0] != excluded][:2]


def read_features(reader, question, passage):
    import numpy as np

    enc = reader.tok.encode(question, passage)
    ids = np.array([enc.ids], dtype=np.int64)
    a, b = reader.net.run(
        ["start_logits", "end_logits"],
        {"input_ids": ids, "attention_mask": np.ones_like(ids)},
    )
    a, b = a[0].astype(float), b[0].astype(float)
    span = best_span(enc, a, b)
    require(span and 0 <= span[0] < span[1] <= len(passage), "Missing or invalid span")
    left = np.array(
        [
            i
            for i, (seq, off) in enumerate(zip(enc.sequence_ids, enc.offsets))
            if seq == 1 and off[1] > off[0]
        ]
    )
    right = left[:, None] + np.arange(32)
    mask = np.isin(right, left)
    scores = (a[left, None] + b[np.minimum(right, len(b) - 1)])[mask]
    top = float(scores.max())
    gap = top - float(np.partition(scores, -2)[-2]) if len(scores) > 1 else 0.0
    logp = top - np.logaddexp.reduce(a) - np.logaddexp.reduce(b)
    return span, [
        float(top - a[0] - b[0]),
        gap,
        math.log(span[1] - span[0]),
        float(logp),
    ]


def trials(group, encoder, reader):
    import numpy as np

    docs = {digest(r["context"]): r["context"] for r in group}
    keys = sorted(docs)
    require(len(keys) == len(group), "Duplicate context")
    index = BM25((k, docs[k]) for k in keys)
    passages = encoder.encode([docs[k] for k in keys], "passage")
    queries = encoder.encode([r["question"] for r in group], "query")
    scores = queries @ passages.T
    require(np.isfinite(scores).all(), "Invalid embeddings")
    for row, values in zip(group, scores, strict=True):
        q = row["question"]
        # Rank first, then suppress a single document without changing corpus statistics.
        orders = [
            index.search(q, 3),
            [
                (keys[j], float(values[j]))
                for j in np.argsort(-values, kind="stable")[:3]
            ],
        ]
        cache = {}
        record = {"id": row["id"], "orders": orders, "runs": []}
        for excluded in (None, digest(row["context"])):
            tops = [candidates(r, excluded) for r in orders]
            agree = int(all(tops) and tops[0][0][0] == tops[1][0][0])
            for dense, items in enumerate(tops):
                if not items:
                    record["runs"].append(None)
                    continue
                key, score = items[0]
                if key not in cache:
                    cache[key] = read_features(reader, q, docs[key])
                span, features = cache[key]
                gap = score - items[1][1] if len(items) > 1 else 0.0
                record["runs"].append(
                    {
                        "doc": key,
                        "span": span,
                        "x": [dense, score, gap, agree, *features],
                    }
                )
        yield record


def check_lock():
    record = json.loads((WORK / "locked.json").read_text())
    require(record["protocol"] == sha(PLAN_PATH), "Protocol drift")
    expected = {f"{l}-{s}.json" for l in PLAN["languages"] for s in PLAN["splits"][:-1]}
    require(
        set(record["logs"]) == expected
        and all(sha(WORK / p) == record["logs"][p] for p in expected),
        "Locked development inputs changed",
    )


def collect(stage, workers):
    from .field_qa import Extractor
    from .models import Encoder

    if stage == "challenge":
        check_lock()
    start = perf_counter()
    groups = partition()
    encoder, reader = Encoder(), Extractor()
    ready = perf_counter()

    def one(job):
        (lang, split), rows = job
        t = perf_counter()
        data = list(trials(rows, encoder, reader))
        path = WORK / (lang + "-" + split + ".json")
        if path.exists():
            require(
                json.loads(path.read_text()) == data,
                "Fresh inference differs. Preserve both runs in separate checkouts",
            )
        else:
            write_json(path, data)
        elapsed = round(perf_counter() - t, 3)
        print(lang, split, len(data), sha(path), elapsed, "seconds", flush=True)
        return path.name, elapsed

    jobs = [
        entry
        for entry in groups.items()
        if ((entry[0][1] == "challenge") == (stage == "challenge"))
    ]
    with ThreadPoolExecutor(workers) as pool:
        times = dict(pool.map(one, jobs))
    write_json(
        WORK / f"{stage}-timing.json",
        {
            "workers": workers,
            "group_seconds": times,
            "setup_seconds": round(ready - start, 3),
            "wall_seconds": round(perf_counter() - start, 3),
            "peak_rss_kib": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
        },
    )


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("stage", choices=["fetch", "development", "challenge"])
    cli.add_argument("--workers", type=int, choices=range(1, 5), default=3)
    args = cli.parse_args()
    if args.stage == "fetch":
        fetch_train()
    else:
        collect(args.stage, args.workers)
