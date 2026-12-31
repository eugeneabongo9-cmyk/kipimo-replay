"""Rebuild the full translation score table from raw passages and spans in SQLite."""

import hashlib
import json
import sqlite3
from contextlib import closing

from .afriqa_run import WORK, components, inputs, persist, require, summarize_row
from .assets import ROOT, sha


def oracle(rows, events):
    """No producer scoring, grouping or cell-order helper is used in this recount."""

    def key(text):
        return hashlib.sha256(text.encode("utf8")).hexdigest()

    texts = {key(r["context"]): r["context"] for r in rows}
    ids = {int(r["id"]) for r in rows}
    require(len(ids) == len(rows) == len(events), "Wrong row count")
    require(
        all(type(r.get("id")) is int for r in events)
        and {r["id"] for r in events} == ids,
        "Duplicate or missing prediction",
    )
    output = {i: {"bm25": "", "e5": ""} for i in ids}
    with closing(sqlite3.connect(":memory:")) as db:
        db.create_function("edges", 1, lambda x: x.strip() if x is not None else None)
        db.executescript("""
            CREATE TABLE questions(id INTEGER PRIMARY KEY,expected TEXT,original TEXT,ref TEXT,offset_in_text INTEGER);
            CREATE TABLE documents(hash TEXT PRIMARY KEY, body TEXT);
            CREATE TABLE ranked(id INTEGER, engine TEXT, form INTEGER, src TEXT, PRIMARY KEY(id,engine,form));
            CREATE TABLE spans(id INTEGER, form INTEGER, hash TEXT, start INTEGER, stop INTEGER, PRIMARY KEY(id,form,hash));
        """)
        db.executemany("INSERT INTO documents VALUES(?,?)", texts.items())
        by_id = {int(x["id"]): x for x in rows}
        for ev in events:
            i = ev["id"]
            gold = by_id[i]
            label = gold["answer_pivot"]
            require(
                len(label["text"]) == len(label["answer_start"]) == 1
                and label["text"][0].strip(),
                "Bad reference count",
            )
            db.execute(
                "INSERT INTO questions VALUES(?,?,?,?,?)",
                (
                    i,
                    key(gold["context"]),
                    gold["context"],
                    label["text"][0],
                    label["answer_start"][0],
                ),
            )
            mt = ev["translation"]
            require(
                type(mt) is str and mt == mt.strip() and type(ev["cap"]) is bool,
                "Bad translation",
            )
            forms = (gold["question_lang"], mt, gold["question_translated"])
            require(set(ev["ranked"]) == {"e5", "bm25"}, "Missing engine")
            needed = set()
            for method, sources in ev["ranked"].items():
                require(type(sources) is list and len(sources) == 3, "Missing search")
                for j, src in enumerate(sources):
                    if src is None:
                        require(method == "bm25" or not forms[j], "Missing E5 result")
                    else:
                        require(src in texts and forms[j], "Unknown source")
                        # Original retrieval feeds all forms. Each English search feeds
                        # just its own reader and the common Kiswahili control.
                        for reader in [0, j] if j else range(3):
                            if forms[reader]:
                                needed.add((reader, src))
                    db.execute(
                        "INSERT INTO ranked VALUES(?,?,?,?)", (i, method, j, src)
                    )
            cached = {}
            for j, src, a, b in ev["spans"]:
                require(
                    type(j) is int and (j, src) in needed, "Unexpected or repeated span"
                )
                needed.remove((j, src))
                require(
                    type(a) is type(b) is int and 0 <= a < b <= len(texts[src]),
                    "Invalid span offsets",
                )
                require(
                    cached.setdefault((forms[j], src), (a, b)) == (a, b),
                    "Inconsistent shared reader",
                )
                db.execute("INSERT INTO spans VALUES(?,?,?,?,?)", (i, j, src, a, b))
            require(
                not needed and ev["calls"] == len(cached),
                "Missing span or inconsistent call count",
            )
        db.execute("PRAGMA query_only=ON")
        for i, engine, position, code, label in db.execute(
            (ROOT / "research/afriqa.sql").read_text()
        ):
            require(len(output[i][engine]) == position, "Bad SQL position")
            output[i][engine] += code
            output[i]["label"] = label
    return output


def audit():
    source = inputs()
    path = WORK / "events.json"
    events = json.loads(path.read_text(encoding="utf8"))
    checked = oracle(source, events)
    docs = {
        hashlib.sha256(r["context"].encode()).hexdigest(): r["context"] for r in source
    }
    compact = []
    for r, ev, group in zip(source, events, components(source), strict=True):
        item = summarize_row(r, ev, docs, group)
        require(
            all(item[k] == v for k, v in checked[item["id"]].items()),
            "Disagreement with SQL",
        )
        compact.append(item)
    from .afriqa import HISTORY, summarize, verified

    snapshot = {
        "version": "5.0.0",
        "events_sha256": sha(path),
        "rows": compact,
        "summary": summarize(compact),
    }
    persist(WORK / "afriqa.json", snapshot)
    require(
        snapshot == verified() and sha(WORK / "afriqa.json") == sha(HISTORY),
        "Local result differs from published evidence",
    )
    print(
        "PASS · independent span audit",
        len(compact) * 14,
        "cells",
        sha(WORK / "afriqa.json"),
    )


def local_evidence():
    """Expand the local-only report after tying raw output to the published audit."""
    from .afriqa import verified

    bundle = verified()
    events_path = WORK / "events.json"
    require(
        sha(events_path) == bundle["events_sha256"], "Private events differ from study"
    )
    raw = json.loads(events_path.read_text(encoding="utf8"))
    rows = inputs()
    checked = oracle(rows, raw)
    docs = {}
    cases = {}
    for gold, event, record in zip(rows, raw, bundle["rows"], strict=True):
        i = record["id"]
        require(
            i == event["id"] == int(gold["id"])
            and all(record[k] == v for k, v in checked[i].items()),
            "Unverified case",
        )
        src = hashlib.sha256(gold["context"].encode()).hexdigest()
        docs[src] = gold["context"]
        cases[i] = {
            "forms": [
                gold["question_lang"],
                event["translation"],
                gold["question_translated"],
            ],
            "source": src,
            "reference": gold["answer_pivot"]["text"][0],
            "ranked": event["ranked"],
            "spans": event["spans"],
        }
    return {"cases": cases, "docs": docs}
