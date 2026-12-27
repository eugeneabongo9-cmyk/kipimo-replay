"""Separate supervision, calibration and matched bilingual evaluation."""

import json
import re
import time

import numpy as np

from .agent import Answer, ScheduleAgent, assess, read
from .assets import OUT, PROTOCOL, ROOT, sha, write_json
from .decision import decide, diagnostic, paired
from .models import Encoder
from .ranking import featurize, logistic, order, sigmoid, train_pairs
from .scenarios import family_names


def confidence_features(q, doc):
    clocks = len(re.findall(r"\d\d:\d\d", doc.text))
    return [
        1.0,
        float(doc.route == q.route and doc.line == q.line),
        float(doc.revision),
        clocks,
        float(clocks == 1),
        float("Boarding" in doc.text or "Kupanda" in doc.text),
    ]


def quality_samples(rows, docs, labels, w):
    for q, features, _ in rows:
        doc = docs[order(features, w)[0]]
        outcome = read(doc, False)
        yield (
            confidence_features(q, doc),
            int(assess(outcome, docs, labels[q.key])),
            outcome,
            labels[q.key],
        )


def confidence(model, params):
    groups = dict(family_names())
    oof = []
    for lang in PROTOCOL["languages"]:
        train, docs, labels = featurize(model, "train", lang)
        for i in range(5):
            held = set(groups["train"][i::5])
            x, _ = train_pairs(
                [row for row in train if row[0].family not in held], labels
            )
            w = logistic(x, np.ones(len(x)), reg=params["regularization"])
            oof.extend(
                quality_samples(
                    [row for row in train if row[0].family in held], docs, labels, w
                )
            )
    raw = logistic([a[0] for a in oof], [a[1] for a in oof], reg=0.005, epochs=400)

    def score_split(split):
        rows = []
        for lang in PROTOCOL["languages"]:
            examples, docs, labels = featurize(model, split, lang)
            rows.extend(quality_samples(examples, docs, labels, params["weights"]))
        logits = np.asarray([a[0] for a in rows]) @ raw
        return rows, np.stack([np.ones_like(logits), logits], axis=1)

    cal, x = score_split("calibrate")
    platt = logistic(x, [a[1] for a in cal], reg=0.01, epochs=400)

    def point(rows, scores, t):
        answered = [
            a for a, p in zip(rows, scores) if p >= t and a[2].value is not None
        ]
        successes = sum(
            a[1] if p >= t else int(a[3][0] is None) for a, p in zip(rows, scores)
        )
        return {
            "coverage": len(answered) / len(rows),
            "risk": 1 - sum(a[1] for a in answered) / len(answered)
            if answered
            else None,
            "accuracy": successes / len(rows),
        }

    tune, tx = score_split("tune")
    thresholds = [0, 0.25, 0.5, 0.75, 0.9, 0.95, 1]
    selected = max(
        thresholds, key=lambda t: point(tune, sigmoid(tx @ platt), t)["accuracy"]
    )
    test, v = score_split("evaluation")
    scores = sigmoid(v @ platt)
    targets = np.array([a[1] for a in test])
    bins = []
    for j in range(5):
        flag = np.minimum((scores * 5).astype(int), 4) == j
        if flag.any():
            bins.append(
                {
                    "lo": j / 5,
                    "n": int(flag.sum()),
                    "confidence": float(scores[flag].mean()),
                    "accuracy": float(targets[flag].mean()),
                }
            )
    return {
        "training_cases": len(oof),
        "calibration_cases": len(cal),
        "selection": selected,
        "brier": float(np.mean((scores - targets) ** 2)),
        "before_calibration_brier": float(np.mean((sigmoid(v[:, 1]) - targets) ** 2)),
        "coefficients": raw.tolist(),
        "platt": platt.tolist(),
        "reliability": bins,
        "thresholds": {str(t): point(test, scores, t) for t in thresholds},
    }


def run():
    model = Encoder()
    params = json.loads((OUT / "ranker.json").read_text())
    calibrate = confidence(model, params)
    rows = []
    log = []
    costs = []
    for lang in PROTOCOL["languages"]:
        items, docs, labels = featurize(model, "evaluation", lang)
        agent = ScheduleAgent(docs, {q.key: r["bm25"] for q, _, r in items})
        for q, features, ranks in items:
            t = time.perf_counter()
            base = docs[ranks["bm25"][0]]
            ranked = docs[order(features, params["weights"])[0]]
            predictions = {
                i + j: read(doc, bool(int(j)))
                for i, doc in zip("01", [base, ranked])
                for j in "01"
            }
            costs.append(1000 * (time.perf_counter() - t))
            gold = labels[q.key]
            answers = {c: assess(a, docs, gold) for c, a in predictions.items()}
            trace = agent.answer(q)
            control = next(
                d
                for d in docs.values()
                if d.line == q.line and d.route == q.route and d.revision == 1
            )
            rows.append(
                dict(
                    case=q.key,
                    lang=lang,
                    family=q.family,
                    route=q.route,
                    answerable=gold[0] is not None,
                    **answers,
                    answered11=predictions["11"].value is not None,
                    answered00=predictions["00"].value is not None,
                    agent=assess(Answer(**trace["answer"]), docs, gold),
                    metadata=assess(read(control), docs, gold),
                )
            )
            log.append({"id": q.key, "trace": trace})
    paired_result = paired(rows)
    power = diagnostic(paired_result["families"])
    stats = {
        lang: {
            metric: sum(r[metric] for r in rows if r["lang"] == lang)
            for metric in ["00", "01", "10", "11", "agent", "metadata"]
        }
        for lang in PROTOCOL["languages"]
    }
    summary = {
        "protocol": sha(ROOT / "research/protocol.json"),
        "counts": stats,
        "total": len(rows),
        "intervals": paired_result,
        "simulation": power,
        "confidence": calibrate,
        "reader_and_rank_only_p95_ms": float(np.quantile(costs, 0.95)),
        "agent_calls": sum(len(e["trace"]["actions"]) for e in log),
    }
    # There is no qualifying end-to-end production timing or independently reviewed test set.
    summary["verdict"] = decide(
        **{k: v for k, v in paired_result.items() if k != "delta"},
        power=power["null_gain_power_at_macro_floor"],
        p95_ms=None,
        verified=True,
        reviewed=False,
    )
    write_json(OUT / "study-events.json", rows)
    write_json(OUT / "agent-events.json", log)
    write_json(OUT / "study.json", summary)
    print(stats, summary["verdict"])


if __name__ == "__main__":
    run()
