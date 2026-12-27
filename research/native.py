"""Linux C++ BM25 backend. Require explicit build and compare every top-20 ID."""

import argparse
import ctypes as ct
import json
import math
import time
from array import array

from .assets import OUT, ROOT, assets, sha, write_json
from .miracl import parse_docs
from .retrieval import BM25, tokens

UInt = ct.c_uint32
Double = ct.c_double


class Posting(ct.Structure):
    _fields_ = [
        ("docs", ct.POINTER(UInt)),
        ("counts", ct.POINTER(UInt)),
        ("length", UInt),
        ("idf", Double),
    ]


def view(a, typ):
    if a.itemsize != ct.sizeof(typ):
        raise ValueError("Incompatible numeric ABI")
    return (typ * len(a)).from_buffer(a)


class FastIndex:
    def __init__(self, idx):
        self.idx = idx
        if len(idx.names) >= 2**31:
            raise ValueError("Corpus exceeds supported size")
        priorities = array("I", [0]) * len(idx.names)
        for rank, i in enumerate(
            sorted(range(len(idx.names)), key=idx.names.__getitem__)
        ):
            priorities[i] = rank
        self.tie = view(priorities, UInt)
        self.norm = view(idx.norm, Double)
        lib = ct.CDLL(str(OUT / "libkipimo.so"))
        self.top = lib.kipimo_topk
        self.top.argtypes = [
            UInt,
            ct.POINTER(Double),
            ct.POINTER(UInt),
            UInt,
            ct.POINTER(Posting),
            UInt,
            ct.POINTER(UInt),
            ct.POINTER(Double),
        ]
        self.top.restype = ct.c_int

    def search(self, query, k=20):
        if k < 1 or k > 100000:
            raise ValueError("Invalid k")
        terms = []
        for t in sorted(set(tokens(query))):
            if t not in self.idx.postings:
                continue
            d, c = self.idx.postings[t]
            terms.append(
                Posting(
                    view(d, UInt),
                    view(c, UInt),
                    len(d),
                    math.log((len(self.tie) + 1) / (len(d) + 0.5)),
                )
            )
        ids = (UInt * k)()
        scores = (Double * k)()
        count = self.top(
            len(self.tie),
            self.norm,
            self.tie,
            len(terms),
            (Posting * len(terms))(*terms),
            k,
            ids,
            scores,
        )
        if count < 0:
            raise RuntimeError("Invalid posting or native allocation failure")
        return [(self.idx.names[ids[i]], scores[i]) for i in range(count)]


def benchmark(lang):
    paths = assets(lang)
    qs = dict(
        s.split("\t", 1)
        for s in paths[f"topics.miracl-v1.0-{lang}-dev.tsv"].read_text().splitlines()
    )
    ref = json.loads((OUT / f"miracl-{lang}-rankings.json").read_text())
    if set(ref) != set(qs):
        raise ValueError("Reference queries mismatch")
    idx = FastIndex(
        BM25(
            parse_docs(paths["docs-0.jsonl.gz"]),
            {t for q in qs.values() for t in tokens(q)},
        )
    )
    runs = {}
    timings = []
    for qid, text in qs.items():
        start = time.perf_counter()
        runs[qid] = [k for k, _ in idx.search(text)]
        timings.append((time.perf_counter() - start) * 1000)
        if runs[qid] != ref[qid]:
            raise ValueError(f"Ranking mismatch for {qid}")
    report = {
        "source_sha256": sha(ROOT / "native/topk.cpp"),
        "parity_queries": len(runs),
        "k": 20,
        "search_p50_ms": sorted(timings)[len(timings) // 2],
        "search_p95_ms": sorted(timings)[int(len(timings) * 0.95)],
        "queries_per_s": 1000 * len(timings) / sum(timings),
    }
    write_json(OUT / f"native-{lang}.json", report)
    print(report)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("lang", choices=["sw", "en"])
    benchmark(p.parse_args().lang)
