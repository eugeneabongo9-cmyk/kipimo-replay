"""Bilingual retrieval ablation and interpretable pairwise logistic ranking."""

import hashlib
import time
from collections import defaultdict

import numpy as np

from .assets import CACHE, OUT, PROTOCOL, ROOT, sha, write_json
from .models import Encoder
from .retrieval import BM25, average, fusion, metrics
from .scenarios import dataset, family_names, validate

FEATURES = [
    "term_score",
    "cosine",
    "reciprocal_rank",
    "line_match",
    "route_match",
    "revision",
    "line_and_route",
]


def sigmoid(x):
    return 1 / (1 + np.exp(-np.clip(x, -40, 40)))


def logistic(x, y, reg=0.01, epochs=250, rate=0.5):
    x = np.asarray(x, float)
    y = np.asarray(y, float)
    if x.ndim != 2 or len(x) == 0 or len(x) != len(y) or not np.isfinite(x).all():
        raise ValueError("Invalid training data")
    w = np.zeros(x.shape[1])
    for _ in range(epochs):
        w -= rate * (x.T @ (sigmoid(x @ w) - y) / len(y) + reg * w)
    return w


def vectors(model, texts, kind):
    fingerprint = hashlib.sha256(
        repr(
            (
                sha(ROOT / "research/assets.json"),
                sha(ROOT / "research/models.py"),
                kind,
                texts,
            )
        ).encode()
    ).hexdigest()
    f = CACHE / (fingerprint + ".npy")
    if f.exists():
        v = np.load(f, allow_pickle=False)
        if v.shape != (len(texts), 384) or not np.isfinite(v).all():
            raise ValueError("Corrupt vector cache")
        return v
    v = model.encode(texts, kind)
    np.save(f, v, allow_pickle=False)
    return v


def featurize(model, split, lang):
    qs, docs, labels = dataset(split, lang)
    return rank_features(model, qs, docs, split, lang), docs, labels


def rank_features(model, qs, docs, split, lang):
    keys = list(docs)
    idx = BM25((p.key, p.text) for p in docs.values())
    start = time.perf_counter()
    d = vectors(model, [p.text for p in docs.values()], "passage")
    q = vectors(model, [x.text for x in qs], "query")
    runtime = time.perf_counter() - start
    cos = q @ d.T
    rows = []
    for i, item in enumerate(qs):
        bm = dict(idx.search(item.text, 40))
        scores = dict(zip(keys, cos[i]))
        dense = [keys[j] for j in np.argsort(-cos[i], kind="stable")[:40]]
        rrf = fusion(list(bm), dense)
        features = {}
        for j, k in enumerate(rrf[:24], 1):
            p = docs[k]
            features[k] = [
                bm.get(k, 0) / 12,
                scores[k],
                1 / j,
                float(item.line == p.line),
                float(item.route == p.route),
                float(p.revision),
                float(item.line == p.line and item.route == p.route),
            ]
        rows.append((item, features, {"bm25": list(bm), "dense": dense, "rrf": rrf}))
    print(
        split, lang, len(rows), round(runtime, 2), "s encoding incl. cache", flush=True
    )
    return rows


def train_pairs(rows, labels):
    x = []
    log = []
    for q, features, _ in rows:
        positive = labels[q.key][1]
        if positive is None or positive not in features:
            continue
        rivals = [d for d in features if d != positive][:4]
        for rival in rivals:
            x.append(np.subtract(features[positive], features[rival]))
            log.append([q.key, positive, rival])
    return np.asarray(x), log


def order(features, w):
    return sorted(features, key=lambda k: (-float(np.dot(features[k], w)), k))


def train(model):
    samples = []
    provenance = []
    for lang in PROTOCOL["languages"]:
        rows, _, labels = featurize(model, "train", lang)
        xs, log = train_pairs(rows, labels)
        samples.extend(xs)
        provenance.extend(log)
    grid = {
        r: logistic(samples, np.ones(len(samples)), reg=r) for r in (0.001, 0.01, 0.1)
    }
    scores = defaultdict(list)
    for lang in PROTOCOL["languages"]:
        rows, _, labels = featurize(model, "tune", lang)
        for q, features, _ in rows:
            p = labels[q.key][1]
            if not p:
                continue
            for r, w in grid.items():
                scores[r].append(metrics(order(features, w), {p})["ndcg10"])
    means = {r: sum(s) / len(s) for r, s in scores.items()}
    best = max(means, key=lambda r: (means[r], r))
    write_json(OUT / "pairs.json", provenance)
    return grid[best], {
        "features": FEATURES,
        "weights": grid[best].tolist(),
        "tune_ndcg10": means,
        "regularization": best,
        "pairs": len(samples),
        "mining_sha256": sha(OUT / "pairs.json"),
    }


def run():
    validate(dict(family_names()))
    model = Encoder()
    weights, meta = train(model)
    write_json(OUT / "ranker.json", meta)
    report = {}
    log = []
    for language in PROTOCOL["languages"]:
        results = defaultdict(list)
        rows, _docs, labels = featurize(model, "evaluation", language)
        for q, features, ranks in rows:
            ranks["reranked"] = order(features, weights)
            p = labels[q.key][1]
            if p:
                for name, rank in ranks.items():
                    results[name].append(metrics(rank, {p}))
            log.append(
                {
                    "case": q.key,
                    "family": q.family,
                    "language": language,
                    "target": p,
                    "rankings": {k: v[:20] for k, v in ranks.items()},
                }
            )
        report[language] = {
            "answerable": len(results["bm25"]),
            **{name: average(scores) for name, scores in results.items()},
        }
    write_json(OUT / "ablation-events.json", log)
    write_json(OUT / "ablation.json", report)
    print(report, flush=True)


if __name__ == "__main__":
    run()
