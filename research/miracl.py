"""Run pinned MIRACL dev queries. Index the predetermined corpus before reading qrels."""

import argparse
import gzip
import json
import platform
import sys
import time
from collections import defaultdict

from .assets import OUT, ROOT, assets, sha, write_json
from .retrieval import BM25, average, metrics, tokens


def parse_docs(path):
    with gzip.open(path, "rt", encoding="utf8") as stream:
        for line in stream:
            row = json.loads(line)
            yield row["docid"], row["title"] + " " + row["text"]


def gold(path):
    rel = defaultdict(set)
    for line in path.read_text(encoding="utf8").splitlines():
        q, _, doc, label = line.split()
        if int(label) > 0:
            rel[q].add(doc)
    return rel


def run(lang):
    paths = assets(lang)
    qs = dict(
        s.split("\t", 1)
        for s in paths[f"topics.miracl-v1.0-{lang}-dev.tsv"]
        .read_text(encoding="utf8")
        .splitlines()
    )
    start = time.perf_counter()
    idx = BM25(
        parse_docs(paths["docs-0.jsonl.gz"]),
        {t for query in qs.values() for t in tokens(query)},
    )
    index_seconds = time.perf_counter() - start
    runs = {}
    lat = []
    for key, query in qs.items():
        t = time.perf_counter()
        runs[key] = [d for d, _ in idx.search(query)]
        lat.append((time.perf_counter() - t) * 1000)
    rel = gold(paths[f"qrels.miracl-v1.0-{lang}-dev.tsv"])
    if set(qs) != set(rel):
        raise ValueError("Unmatched topics and positive qrels")
    available = set(idx.names)
    coverage = sum(bool(v & available) for v in rel.values())
    rows = {k: metrics(runs[k], rel[k]) for k in qs}
    mem = None
    if sys.platform.startswith("linux"):
        import resource

        mem = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024
    result = {
        "profile": "MIRACL dev, binary relevance",
        "language": lang,
        "corpus": "full" if lang == "sw" else "official shard 0 only",
        "documents": len(available),
        "topics": len(qs),
        "topics_with_indexed_positive": coverage,
        "metrics": average(list(rows.values())),
        "index_s": index_seconds,
        "search_p50_ms": sorted(lat)[len(lat) // 2],
        "search_p95_ms": sorted(lat)[int(len(lat) * 0.95)],
        "queries_per_s": 1000 * len(lat) / sum(lat),
        "process_peak_mib_linux": mem,
        "python": platform.python_version(),
        "machine": platform.machine(),
        "asset_manifest": sha(ROOT / "research/assets.json"),
    }
    write_json(OUT / f"miracl-{lang}-rankings.json", runs)
    result["rankings_sha256"] = sha(OUT / f"miracl-{lang}-rankings.json")
    write_json(OUT / f"miracl-{lang}.json", result)
    print(json.dumps(result, indent=2), flush=True)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("lang", choices=["en", "sw"])
    run(p.parse_args().lang)
