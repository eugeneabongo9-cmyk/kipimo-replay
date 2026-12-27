"""Two search changes crossed with two readers. The predictor never sees labels."""

import hashlib
import json
import math
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CELLS = ("00", "10", "01", "11")
CLOCK = r"\b(?:[01]\d|2[0-3]):[0-5]\d\b"


def fixture(name):
    return json.loads((ROOT / "fixtures" / (name + ".json")).read_text(encoding="utf8"))


def digest():
    h = hashlib.sha256()
    for name in ("timetables", "questions", "gold"):
        h.update((ROOT / "fixtures" / (name + ".json")).read_bytes())
    return h.hexdigest()


def tokens(text, mode):
    words = set(re.findall(r"\w+", text.casefold()))
    if mode == "base":
        return words
    if mode == "strip":
        return {word for word in words if len(word) > 1}
    if mode == "protect":
        return {word for word in words if len(word) > 1 or word.isdecimal()}
    raise ValueError(f"unknown tokenizer {mode}")


def retrieve(text, lang, docs, mode):
    """Binary term overlap weighted by smoothed IDF. Break ties by ID."""
    query = tokens(text, mode)
    index = {d: tokens(s, mode) for d, locale, s in docs if locale == lang}
    if not index:
        raise ValueError(f"no corpus for {lang}")
    weights = {
        w: 1
        + math.log((1 + len(index)) / (1 + sum(w in bag for bag in index.values())))
        for w in query
    }
    scores = {
        d: math.fsum(weights[w] for w in sorted(query & bag))
        for d, bag in index.items()
    }
    return sorted(scores, key=lambda d: (-scores[d], d))[:2]


def read(text, revised):
    marked = re.search(r"(?:Now|Sasa)\s+(" + CLOCK + ")", text, flags=re.IGNORECASE)
    if revised and marked:
        return marked[1]
    first = re.search(CLOCK, text)
    return first[0] if first else None


def predict(variant, questions, docs):
    if variant not in ("candidate", "repair"):
        raise ValueError("unsupported variant")
    change = "strip" if variant == "candidate" else "protect"
    corpus = {doc: txt for doc, _, txt in docs}
    rows = []
    for qid, lang, text in questions:
        for i, mode in enumerate(("base", change)):
            hits = retrieve(text, lang, docs, mode)
            for j in range(2):
                answer = read(corpus[hits[0]], bool(j))
                rows.append(
                    {
                        "id": qid,
                        "lang": lang,
                        "cell": f"{i}{j}",
                        "hits": hits.copy(),
                        "answer": answer,
                        "citation": hits[0] if answer else None,
                    }
                )
    return rows


def summarize(rows, questions, labels):
    langs = {q: lang for q, lang, _ in questions}
    if len(langs) != len(questions) or set(langs) != set(labels) or not langs:
        raise ValueError("manifest mismatch")
    groups = sorted(set(langs.values()))
    results = {
        "all": {c: 0 for c in CELLS},
        **{k: {c: 0 for c in CELLS} for k in groups},
    }
    seen = set()
    for row in rows:
        q, cell, lang = row["id"], row["cell"], row["lang"]
        if (q, cell) in seen or cell not in CELLS or langs.get(q) != lang:
            raise ValueError("invalid pair")
        seen.add((q, cell))
        if [row["answer"], row["citation"]] == labels[q]:
            results[lang][cell] += 1
            results["all"][cell] += 1
    if len(seen) != len(langs) * len(CELLS):
        raise ValueError("incomplete grid")
    losses = [k for k in groups if results[k]["11"] < results[k]["00"]]
    return {
        "counts": results,
        "regressions": losses,
        "decision": "BLOCK_FIXTURE" if losses else "PASS_FIXTURE",
    }


def run(variant):
    questions = fixture("questions")
    events = predict(variant, questions, fixture("timetables"))
    return {
        "schema": "kipimo.fixture.v1",
        "variant": variant,
        "fixture_sha256": digest(),
        "events": events,
        **summarize(events, questions, fixture("gold")),
    }
