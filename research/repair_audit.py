"""Score raw local outputs. Only categorical observations and counts leave the cache."""

import json
import re
import sqlite3
import string
import unicodedata
from collections import Counter
from contextlib import closing

from .afriqa import verified as previous
from .afriqa_run import components, persist, require
from .assets import ROOT, sha
from .field_qa import digest
from .repair import HISTORY, chrf, summarize, verified
from .repair_run import WORK, lock, prepare, select
from .selective_run import norm

METHODS = ("opus", "nllb")
WORDS = {"who", "what", "when", "where", "why", "which", "how", "whose", "whom"}


def proxies(sw, ref, translations):
    # Use human wording only at scoring time. Lexical preservation is not an entity label.
    source = re.findall(r"[^\W_]+", unicodedata.normalize("NFKC", sw))
    targets = set(norm(ref).split())
    anchors = {
        w.casefold()
        for i, w in enumerate(source)
        if (w.isdigit() or (i and w[0].isupper() and w.isalpha() and len(w) >= 3))
        and w.casefold() in targets
    }

    def first(text):
        return next((t for t in norm(text).split() if t in WORDS), None)

    key = first(ref)
    checks = (
        "".join(str(int(anchors <= set(norm(t).split()))) for t in translations)
        if anchors
        else "--"
    )
    intent = "".join(str(int(first(t) == key)) for t in translations) if key else "--"
    return checks, intent


def grams(sentence):
    # SacreBLEU 2.5 separates at most one endpoint punctuation mark per word.
    words = []
    for word in sentence.split():
        if len(word) > 1 and word[-1] in string.punctuation:
            words.extend([word[:-1], word[-1]])
        elif len(word) > 1 and word[0] in string.punctuation:
            words.extend([word[0], word[1:]])
        else:
            words.append(word)
    for seq, max_n in (("".join(sentence.split()), 6), (tuple(words), 2)):
        for n in range(1, max_n + 1):
            yield Counter(seq[j : j + n] for j in range(len(seq) - n + 1))


def counts(pairs):
    out = [[0, 0, 0] for _ in range(8)]
    for hypothesis, reference in pairs:
        for totals, h, r in zip(out, grams(hypothesis), grams(reference), strict=True):
            totals[0] += sum(h.values()) if r else 0
            totals[1] += sum(r.values())
            totals[2] += sum((h & r).values())
    return out


def check_rows(rows, events, replay=False):
    ids = set()
    keys = {"id", "opus", "nllb", "opus_cap", "nllb_cap"}
    if replay:
        keys.update(["src", "spans"])
    for row, ev in zip(rows, events, strict=True):
        require(type(ev) is dict and set(ev) == keys, "Invalid raw fields")
        require(
            type(ev["id"]) is int
            and ev["id"] == int(row["id"])
            and ev["id"] not in ids,
            "Wrong prediction ID",
        )
        ids.add(ev["id"])
        for k in METHODS:
            require(
                type(ev[k]) is str
                and ev[k] == ev[k].strip()
                and type(ev[k + "_cap"]) is bool,
                "Bad translation record",
            )


def development(rows, events):
    import sacrebleu
    from sacrebleu.metrics import CHRF

    require(sacrebleu.__version__ == "2.5.1", "Wrong SacreBLEU version")
    check_rows(rows, events)
    result = {"checks": []}
    for r, ev in zip(rows, events, strict=True):
        result["checks"].append(
            [
                ev["id"],
                *proxies(
                    r["question"], r["translated_question"], [ev[k] for k in METHODS]
                ),
            ]
        )
    refs = [r["translated_question"] for r in rows]
    for k in METHODS:
        texts = [ev[k] for ev in events]
        result[k] = counts(zip(texts, refs, strict=True))
        metric = CHRF(word_order=2)
        score = metric.corpus_score(texts, [refs])
        require(round(score.score, 6) == chrf(result[k]), "Independent chrF++ differs")
        result["signature"] = str(metric.get_signature())
    return result


def oracle(rows, events, docs):
    """Independent slice and source check. Unicode offsets exclude the right endpoint."""
    with closing(sqlite3.connect(":memory:")) as db:
        db.create_function(
            "trim_edges", 1, lambda text: text.strip() if text is not None else None
        )
        db.executescript("""
        CREATE TABLE labels(id INTEGER PRIMARY KEY,target TEXT,ref TEXT);
        CREATE TABLE docs(key TEXT PRIMARY KEY,body TEXT);
        CREATE TABLE spans(id INTEGER,cell INTEGER,source TEXT,left_edge INTEGER,right_edge INTEGER,PRIMARY KEY(id,cell));
        """)
        db.executemany("INSERT INTO docs VALUES(?,?)", docs.items())
        db.executemany(
            "INSERT INTO labels VALUES(?,?,?)",
            [
                (int(r["id"]), digest(r["context"]), r["answer_pivot"]["text"][0])
                for r in rows
            ],
        )
        for ev in events:
            for j, span in enumerate(ev["spans"]):
                db.execute(
                    "INSERT INTO spans VALUES(?,?,?,?,?)",
                    (
                        ev["id"],
                        j,
                        ev["src"],
                        *(span if span is not None else [None, None]),
                    ),
                )
        db.execute("PRAGMA query_only=ON")
        codes = {int(r["id"]): "" for r in rows}
        for i, j, c in db.execute((ROOT / "research/repair.sql").read_text()):
            require(j == len(codes[i]), "Cell order changed")
            codes[i] += c
    return codes


def shape(code, answer, reference):
    """Post hoc triage only. Never change the locked success label or select an answer."""
    if code != "S":
        return code
    prediction, gold = norm(answer or ""), norm(reference)
    if not prediction or not gold:
        return "X"
    if prediction == gold:
        return "F"
    if " " + gold + " " in " " + prediction + " ":
        return "L"
    if " " + prediction + " " in " " + gold + " ":
        return "P"
    return "X"


def replay(rows, events):
    check_rows(rows, events, True)
    docs = {digest(r["context"]): r["context"] for r in rows}
    result = []
    for row, ev, group in zip(rows, events, components(rows), strict=True):
        require(
            ev["src"] in docs and type(ev["spans"]) is list and len(ev["spans"]) == 4,
            "Missing source or reader",
        )
        body = docs[ev["src"]]
        ref = row["answer_pivot"]["text"][0]
        p = row["answer_pivot"]["answer_start"][0]
        target = row["context"]
        label = (
            "exact"
            if p >= 0 and target[p : p + len(ref)] == ref
            else "moved"
            if ref.strip() in target
            else "absent"
        )
        codes = ""
        shapes = ""
        for j, span in enumerate(ev["spans"]):
            if ev[METHODS[j % 2]]:
                require(
                    type(span) is list
                    and len(span) == 2
                    and all(type(x) is int for x in span)
                    and 0 <= span[0] < span[1] <= len(body),
                    "Invalid reader span",
                )
                answer = body[span[0] : span[1]].strip()
            else:
                require(span is None, "Unexpected answer to empty translation")
                answer = None
            codes += (
                "D"
                if body != target
                else "?"
                if label == "absent"
                else "Y"
                if answer == ref.strip()
                else "S"
            )
            shapes += shape(codes[-1], answer, ref)
        result.append(
            {
                "id": ev["id"],
                "group": group,
                "label": label,
                "cells": codes,
                "shape": shapes,
            }
        )
    sql = oracle(rows, events, docs)
    require(
        all(r["cells"] == sql[r["id"]] for r in result),
        "Independent span audit differs",
    )
    return result


def build():
    archive = prepare()
    dev = select(archive)
    path = WORK / "events.json"
    raw = json.loads(path.read_text(encoding="utf8"))
    require(set(raw) == {"dev", "replay"}, "Unexpected partition")
    old = previous()
    rows = replay(archive, raw["replay"])
    for item, baseline in zip(rows, old["rows"], strict=True):
        require(item["id"] == baseline["id"], "Prior ordering changed")
        item["original"] = baseline["e5"][0]
    flags = {
        part: {
            k: {
                "capped": sum(r[k + "_cap"] for r in events),
                "empty": sum(not r[k] for r in events),
            }
            for k in METHODS
        }
        for part, events in raw.items()
    }
    bundle = {
        "rows": rows,
        "dev": development(dev, raw["dev"]),
        "events_sha256": sha(path),
        "version": lock()["version"],
        "flags": flags,
    }
    bundle["summary"] = summarize(bundle, old)
    persist(WORK / "reader-repair.json", bundle)
    return bundle, archive, raw["replay"]


def audit(local=False):
    bundle, archive, events = build()
    require(
        verified() == bundle and sha(HISTORY) == sha(WORK / "reader-repair.json"),
        "Local evidence differs from study",
    )
    print(
        "PASS · SQL verified",
        len(archive) * 4,
        "reader decisions and SacreBLEU agreed on both scores",
    )
    if local:
        from kipimo.__main__ import save
        from kipimo.report import render

        docs = {digest(r["context"]): r["context"] for r in archive}
        cases = {
            ev["id"]: {
                "sw": r["question_lang"],
                "ref": r["answer_pivot"]["text"][0],
                **ev,
            }
            for r, ev in zip(archive, events, strict=True)
        }
        dest = WORK / "reader-local.html"
        render(
            save("candidate"),
            save("repair"),
            dest,
            reader_local={"docs": docs, "cases": cases},
        )
        print("Private source text and predictions · keep local", dest)
