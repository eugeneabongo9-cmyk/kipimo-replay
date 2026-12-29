"""Freeze confidence weights on development rows, score the challenge exactly once."""

import argparse
import json
import math

from .assets import sha, write_json
from .field_qa import digest
from .selective import LANGS, PLAN, choose, require, summarize
from .selective_run import PLAN_PATH, TRAIN, WORK, partition

LOCK = WORK / "locked.json"


def sigmoid(logit):
    import numpy as np

    return np.exp(-np.logaddexp(0, -logit))


def fit(x, y):
    import numpy as np

    x, y = np.asarray(x, dtype=float), np.asarray(y, dtype=float)
    require(
        x.ndim == 2
        and y.shape == (len(x),)
        and np.isfinite(x).all()
        and set(y.tolist()) == {0.0, 1.0},
        "Bad fitting rows",
    )
    center = x.mean(axis=0)
    scale = x.std(axis=0)
    scale[scale == 0] = 1.0
    z = (x - center) / scale
    weights = np.zeros(z.shape[1])
    bias = 0.0
    for _ in range(500):
        residual = sigmoid(z @ weights + bias) - y
        weights -= 0.2 * (z.T @ residual / len(y) + 0.01 * weights)
        bias -= 0.2 * float(residual.mean())
    return {
        "center": center.tolist(),
        "scale": scale.tolist(),
        "weights": weights.tolist(),
        "bias": bias,
    }


def linear(x, model):
    import numpy as np

    return ((np.asarray(x) - model["center"]) / model["scale"]) @ model[
        "weights"
    ] + model["bias"]


def predict(x, model):
    raw = linear(x, model["fit"])
    scaled = linear([[float(raw)]], model["scale"])[0]
    return [round(1e6 * float(sigmoid(z))) for z in (raw, scaled)]


def labels(group):
    import pyarrow.parquet as pq

    data = pq.read_table(
        TRAIN,
        columns=["id", "answers"],
        filters=[("id", "in", [r["id"] for r in group])],
    ).to_pylist()
    return {
        r["id"]: {v.strip() for v in r["answers"]["text"] if v.strip()} for r in data
    }


def load(group, path, answers):
    docs = {digest(r["context"]): r["context"] for r in group}
    records = json.loads(path.read_text())
    output = []
    for item, event in zip(group, records, strict=True):
        refs = answers[item["id"]]
        require(
            any(ref in item["context"] for ref in refs),
            "Reference has no textual support",
        )
        require(event["id"] == item["id"] and len(event["runs"]) == 4, "Broken pairing")
        key = digest(item["context"])
        row = []
        for pos, trial in enumerate(event["runs"]):
            if trial is None:
                require(pos % 2 == 0, "Dense retrieval missing")
                row.append(None)
                continue
            d = trial["doc"]
            i, j = trial["span"]
            require(
                d in docs
                and all(type(k) is int for k in (i, j))
                and 0 <= i < j <= len(docs[d])
                and (pos < 2 or key != d),
                "Invalid source",
            )
            require(
                len(trial["x"]) == len(PLAN["features"])
                and all(
                    type(v) in (float, int) and math.isfinite(v) for v in trial["x"]
                ),
                "Invalid feature",
            )
            y = int(key == d and docs[d][i:j].strip() in refs)
            row.append((trial["x"], y))
        output.append(row)
    return output


def compact(groups, model):
    return {
        lang: [
            [
                None if item is None else [item[1], *predict(item[0], model)]
                for item in row
            ]
            for row in rows
        ]
        for lang, rows in groups.items()
    }


def train(blocks):
    model = {}
    for split in ("fit", "scale"):
        x, y = zip(
            *(
                event
                for lang in LANGS
                for row in blocks[split][lang]
                for event in row
                if event
            )
        )
        if split == "scale":
            x = linear(x, model["fit"])[:, None]
        model[split] = fit(x, y)
    tune = compact(blocks["tune"], model)
    return model, tune, choose(tune)


def persist(path, record):
    if path.exists():
        require(
            json.loads(path.read_text()) == record,
            "Conflicting earlier run. Preserve it and use a fresh checkout",
        )
    else:
        write_json(path, record)


def run(challenge=False):
    from .selective_audit import independent_labels, recount, verify_policy

    if challenge:
        expected = json.loads(LOCK.read_text())
    groups = partition()

    def batch(split):
        data = {}
        for lang in LANGS:
            path = WORK / f"{lang}-{split}.json"
            raw = groups[lang, split]
            data[lang] = load(raw, path, labels(raw))
            independent_labels(raw, path, data[lang])
        return data

    def fingerprints(splits):
        paths = (WORK / f"{lang}-{split}.json" for lang in LANGS for split in splits)
        return {p.name: sha(p) for p in paths}

    development = PLAN["splits"][:-1]
    dev_hashes = fingerprints(development)
    blocks = {s: batch(s) for s in development}
    model, tune, threshold = train(blocks)
    verify_policy(blocks["tune"], model, tune, threshold)
    locked = {
        "protocol": sha(PLAN_PATH),
        "logs": dev_hashes,
        "model": model,
        "threshold_ppm": threshold,
    }
    require(fingerprints(development) == dev_hashes, "Development changed during fit")
    if not challenge:
        persist(LOCK, locked)
        print("FROZEN", sha(LOCK), "threshold ppm", threshold)
        return
    require(locked == expected, "Locked model or input changed")
    challenge_hashes = fingerprints(["challenge"])
    new = batch("challenge")
    rows = compact(new, model)
    verify_policy(new, model, rows)
    summary = summarize(rows, threshold)
    recount(rows, summary)
    require(
        challenge_hashes == fingerprints(["challenge"])
        and locked == json.loads(LOCK.read_text()),
        "Challenge or model changed during evaluation",
    )
    bundle = {
        "version": PLAN["version"],
        "lock": sha(LOCK),
        "recipe": locked,
        "raw": challenge_hashes,
        "tune": tune,
        "challenge": rows,
        "summary": summary,
    }
    target = WORK / "selective.json"
    if target.exists():
        require(
            json.loads(target.read_text()) == bundle, "Different challenge evidence"
        )
    else:
        target.write_text(
            json.dumps(bundle, allow_nan=False, separators=(",", ":"), sort_keys=True)
            + "\n"
        )
    print(
        "AUDITED",
        sha(target),
        summary["diagnostic"],
        "production",
        summary["production"],
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=["lock", "evaluate"])
    try:
        run(parser.parse_args().stage == "evaluate")
    except (KeyError, TypeError, ValueError, OSError, IndexError) as err:
        print("INVALID", err)
        raise SystemExit(3)
