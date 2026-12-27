"""Isolate the optimizer from neural inference and locate divergence in fresh training runs."""

import argparse
import hashlib
import json
import math
import platform
import sys
import tempfile
from pathlib import Path

from .assets import OUT, ROOT, sha, write_json
from .scenarios import dataset

REFERENCE = ROOT / "evidence"
STAGES = ("corpus", "embeddings", "pairs", "features", "weights")
TOLERANCE = 1e-10


def require(condition, message):
    if not condition:
        raise ValueError(message)


def canonical(obj):
    return json.dumps(
        obj, allow_nan=False, ensure_ascii=False, sort_keys=True, separators=(",", ":")
    )


def fingerprint(obj):
    return hashlib.sha256(canonical(obj).encode()).hexdigest()


def projected_weights(x, reg):
    """Independent scalar batch gradient for 250 full-batch steps against positive-minus-rival rows."""
    require(len(x) > 0 and 0 < reg < 1, "Invalid optimization settings")
    w = [0.0] * 7
    scale = 0.5 / len(x)
    for _ in range(250):
        g = [0.0] * 7
        a, b, c, d, e, f, h = w
        for row in x:
            u, v, t, l, r, s, m = row
            dot = a * u + b * v + c * t + d * l + e * r + f * s + h * m
            p = 1 / (1 + math.exp(dot))
            for j in range(7):
                g[j] += p * row[j]
        w = [(1 - 0.5 * reg) * w[j] + scale * g[j] for j in range(7)]
    return w


def restore(lang, entries):
    """Rebuild four structural feature differences from the original synthetic corpus."""
    queries, docs, truth = dataset("train", lang)
    by_key = {q.key: q for q in queries}
    seen = set()
    for key, rivals in entries:
        require(
            key in by_key and key not in seen and len(rivals) == 4,
            "Invalid training question",
        )
        seen.add(key)
        q = by_key[key]
        positive = truth[key][1]
        require(positive in docs, "Missing positive")
        distinct = set()
        for neg, term, sim, rr in rivals:
            require(
                neg in docs and neg != positive and neg not in distinct,
                "Invalid negative",
            )
            require(
                all(
                    type(x) in (int, float) and math.isfinite(x)
                    for x in (term, sim, rr)
                )
                and abs(rr) <= 1
                and abs(sim) <= 2,
                "Invalid feature",
            )
            distinct.add(neg)
            doc = docs[neg]
            line, route = int(doc.line == q.line), int(doc.route == q.route)
            yield (
                [key, positive, neg],
                [
                    term,
                    sim,
                    rr,
                    1 - line,
                    1 - route,
                    docs[positive].revision - doc.revision,
                    1 - line * route,
                ],
            )


def load(path):
    return json.loads(path.read_text(encoding="utf8"))


def reference():
    path = REFERENCE / "ranker.json"
    require(
        sha(path) == load(REFERENCE / "manifest.json")["published"]["ranker.json"],
        "Ranker digest drift",
    )
    return load(path)


def replay(base=REFERENCE):
    target = reference()
    stages = load(base / "training.json")["stages"]
    matrices = []
    pairs = []
    for lang in ("en", "sw"):
        path = base / f"train-{lang}.json"
        require(sha(path) == stages["features"][lang], "Training feature drift")
        for pair, x in restore(lang, load(path)):
            matrices.append(x)
            pairs.append(pair)
    # Match the original indented provenance log, including ordering and newline.
    expected = (json.dumps(pairs, indent=2, ensure_ascii=False) + "\n").encode()
    require(
        len(pairs) == target["pairs"]
        and hashlib.sha256(expected).hexdigest()
        == target["mining_sha256"]
        == stages["pairs"],
        "Mined pairs changed",
    )
    weights = projected_weights(matrices, target["regularization"])
    error = max(abs(a - b) for a, b in zip(weights, target["weights"], strict=True))
    require(error <= TOLERANCE, "Optimizer drift")
    return {"pairs": len(pairs), "max_abs_error": error, "weights": weights}


def capture():
    """Run in a separate CLI process with a new vector directory. Never reuse a training cache."""
    import numpy as np
    import onnxruntime as ort

    from . import ranking

    original = reference()
    hashes = {"corpus": {}, "embeddings": {}, "features": {}}

    class Recorder(ranking.Encoder):
        def encode(self, texts, prefix):
            values = super().encode(texts, prefix)
            key = f"{self.lang}/{prefix}"
            hashes["corpus"][key] = fingerprint(texts)
            hashes["embeddings"][key] = hashlib.sha256(
                values.astype("<f8").tobytes()
            ).hexdigest()
            return values

    model = Recorder()
    pairs = []
    samples = []
    OUT.mkdir(exist_ok=True)
    old = ranking.CACHE
    try:
        with tempfile.TemporaryDirectory(dir=OUT) as tmp:
            ranking.CACHE = Path(tmp)
            for lang in ("en", "sw"):
                model.lang = lang
                rows, _, labels = ranking.featurize(model, "train", lang)
                x, keys = ranking.train_pairs(rows, labels)
                parts = {}
                for (key, _, neg), vector in zip(keys, x, strict=True):
                    parts.setdefault(key, []).append([neg, *vector[:3].tolist()])
                entries = list(parts.items())
                rebuilt = list(restore(lang, entries))
                require(
                    keys == [k for k, _ in rebuilt]
                    and np.array_equal(x, [v for _, v in rebuilt]),
                    "Reconstructed features differ",
                )
                path = OUT / f"train-{lang}.json"
                path.write_text(
                    "[\n" + ",\n".join(canonical(v) for v in entries) + "\n]\n",
                    encoding="utf8",
                )
                hashes["features"][lang] = sha(path)
                pairs.extend(keys)
                samples.extend(x)
    finally:
        ranking.CACHE = old
    write_json(OUT / "training-pairs.json", pairs)
    hashes["pairs"] = sha(OUT / "training-pairs.json")
    weights = ranking.logistic(
        samples, np.ones(len(samples)), reg=original["regularization"]
    ).tolist()
    hashes["weights"] = fingerprint(weights)
    cpu = platform.machine()
    info = Path("/proc/cpuinfo")
    if info.exists():
        cpu = next(
            (
                s.partition(":")[2].strip()
                for s in info.read_text().splitlines()
                if s.startswith("model name")
            ),
            cpu,
        )
    result = {
        "runtime": {
            "onnxruntime": ort.__version__,
            "numpy": np.__version__,
            "python": platform.python_version(),
            "cpu": cpu,
        },
        "stages": hashes,
        "pairs": len(pairs),
        "weights": weights,
        "reg": original["regularization"],
    }
    write_json(OUT / "training.json", result)
    return result


def compare(ref, observed):
    for name in STAGES:
        if ref[name] != observed[name]:
            return name
    return None


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument(
        "--capture",
        action="store_true",
        help="Regenerate hard negatives with pinned E5 files and compare hashes",
    )
    if cli.parse_args().capture:
        fresh = capture()
        mismatch = compare(load(REFERENCE / "training.json")["stages"], fresh["stages"])
        if mismatch:
            print(
                "DRIFT · first differing stage",
                mismatch,
                "· inspect build/training.json",
            )
            return 2
        replay(OUT)
        print("MATCH · all five stages")
    result = replay()
    print(
        "PASS · optimizer replay",
        result["pairs"],
        "pairs · maximum absolute error",
        result["max_abs_error"],
    )
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (OSError, ValueError, TypeError, KeyError, OverflowError) as exc:
        print("INVALID", exc, file=sys.stderr)
        sys.exit(3)
