"""Check frozen outputs before joining reference answers, then audit with SQLite."""

import json
import sqlite3
from contextlib import closing

from kipimo.audit import unique

from .afriqa_run import persist, require
from .assets import ROOT, sha
from .field_qa import digest
from .priority import SNAPSHOT, inspect, locked, protocol, summarize
from .priority_run import BLIND, FROZEN, WORK, inputs, signal
from .repair import verified
from .selective_run import TRAIN


def scored(rows, events, docs, refs):
    """Independent raw-text and offset checks for both arms, including changed citations."""
    output = []
    with closing(sqlite3.connect(":memory:")) as db:
        db.create_function("edge", 1, str.strip)
        db.executescript("""
        CREATE TABLE question(i INTEGER PRIMARY KEY,target TEXT,extractable INTEGER);
        CREATE TABLE document(src TEXT PRIMARY KEY,body TEXT);
        CREATE TABLE reference(i INTEGER,text TEXT);
        CREATE INDEX by_case ON reference(i,text);
        CREATE TABLE prediction(i INTEGER, arm INTEGER, src TEXT,lo INTEGER,hi INTEGER,PRIMARY KEY(i,arm));
        """)
        db.executemany("INSERT INTO document VALUES(?,?)", docs.items())
        for i, (item, arms, values) in enumerate(zip(rows, events, refs, strict=True)):
            require(type(arms) is list and len(arms) == 2, "Missing prediction")
            require(
                values and all(isinstance(x, str) and x.strip() for x in values),
                "Bad reference",
            )
            gold = {x.strip() for x in values}
            body = item["context"]
            exists = any(x in body for x in gold)
            target = digest(body)
            db.execute("INSERT INTO question VALUES(?,?,?)", (i, target, exists))
            db.executemany("INSERT INTO reference VALUES(?,?)", [(i, v) for v in gold])
            code = ""
            for j, arm in enumerate(arms):
                require(
                    type(arm) is dict
                    and set(arm) == {"source", "span", "margin"}
                    and arm["source"] in docs,
                    "Bad citation",
                )
                key = arm["source"]
                text = docs[key]
                span = arm["span"]
                require(
                    type(span) is list
                    and len(span) == 2
                    and all(type(x) is int for x in span)
                    and 0 <= span[0] < span[1] <= len(text),
                    "Bad span offsets",
                )
                db.execute(
                    "INSERT INTO prediction VALUES(?,?,?,?,?)", (i, j, key, *span)
                )
                value = text[span[0] : span[1]].strip()
                code += (
                    "D"
                    if body != text
                    else "?"
                    if not exists
                    else "Y"
                    if value in gold
                    else "S"
                )
            output.append({**signal(i, arms, docs), "result": code})
        db.execute("PRAGMA query_only=ON")
        sql = db.execute((ROOT / "research/priority.sql").read_text()).fetchall()
        require(
            sql == [(r["id"], r["result"], r["change"]) for r in output],
            "SQL source, span or change mismatch",
        )
    return output


def read_frozen():
    require(
        {p.name: sha(p) for p in (BLIND, FROZEN)} == locked(),
        "Outputs changed before scoring",
    )
    raw = json.loads(BLIND.read_text(), object_pairs_hook=unique)
    queues = json.loads(FROZEN.read_text(), object_pairs_hook=unique)
    require(
        queues["predictions_sha256"] == sha(BLIND)
        and set(raw) == {"english_ids", "reader", "search"},
        "Wrong predictions",
    )
    return raw, queues


def check_overlap(earlier, sample):
    """Check pairwise overlap without the producer's greedy filter or its Jaccard shortcut."""
    import unicodedata
    from fractions import Fraction
    from itertools import chain

    def clean(s):
        text = unicodedata.normalize("NFKC", s or "").casefold()
        return " ".join("".join(c if c.isalnum() else " " for c in text).split())

    seen = {k: set() for k in ("title", "context", "question")}
    # Indexed word sets make it possible to ignore disjoint pairs exactly.
    by_term = {}
    words = []
    for check, row in chain(((False, r) for r in earlier), ((True, r) for r in sample)):
        for field, used in seen.items():
            normalized = clean(row[field])
            if check:
                require(
                    normalized and normalized not in used,
                    "Overlapping or empty " + field,
                )
            used.add(normalized)
        tokens = frozenset(clean(row["question"]).split())
        if check:
            matches = set().union(*(by_term.get(t, ()) for t in tokens))
            for j in matches:
                other = words[j]
                if min(len(tokens), len(other)) * 5 < max(len(tokens), len(other)) * 4:
                    continue
                require(
                    Fraction(len(tokens & other), len(tokens | other)) < Fraction(4, 5),
                    "Near duplicate question",
                )
        for token in tokens:
            by_term.setdefault(token, []).append(len(words))
        words.append(tokens)


def earlier_text(archive):
    from .field_qa import data
    from .pilot import reserve
    from .repair_run import select
    from .selective_run import partition

    for _, group in data():
        yield from group
    for group in [*partition().values(), *reserve().values()]:
        yield from group
    for row in archive:
        for field in ("question_lang", "question_translated"):
            yield {
                "question": row[field],
                "context": row["context"],
                "title": row["title"],
            }
    for row in select(archive):
        for field in ("question", "translated_question"):
            yield {"question": row[field], "context": "", "title": ""}


def build():
    import pyarrow.parquet as pq

    raw, queues = read_frozen()
    v6, archive, english = inputs()
    require(raw["english_ids"] == [r["id"] for r in english], "Article sample changed")
    check_overlap(earlier_text(archive), english)
    # AfriQA IDs have gaps. Queues use zero-based positions in the verified file.
    prior = verified()
    verified_ids = [r["id"] for r in prior["rows"]]
    for i, (row, old, arms) in enumerate(zip(archive, v6, raw["reader"], strict=True)):
        require(
            old["id"] == int(row["id"]) == verified_ids[i]
            and [c["span"] for c in arms] == old["spans"][:2]
            and all(c["source"] == old["src"] for c in arms),
            "Reader input or span changed",
        )
    # Retrieve held-out labels only after verifying both frozen files.
    gold = {
        r["id"]: r["answers"]["text"]
        for r in pq.read_table(TRAIN, columns=["id", "answers"]).to_pylist()
    }
    data = {
        "version": protocol()["version"],
        "production": "HOLD",
        "predictions_sha256": sha(BLIND),
        "queues_sha256": sha(FROZEN),
        "cohorts": {},
    }
    views = {}
    for name, rows in (("search", english), ("reader", archive)):
        docs = {digest(r["context"]): r["context"] for r in rows}
        refs = [
            gold[r["id"]] if name == "search" else r["answer_pivot"]["text"][:1]
            for r in rows
        ]
        compact = scored(rows, raw[name], docs, refs)
        result, orders = summarize(compact)
        require(orders == queues[name], "Rankings changed after unblinding")
        data["cohorts"][name] = {"rows": compact, "summary": result}
        views[name] = {
            "docs": docs,
            "cases": [
                {
                    "q": r["question"] if name == "search" else r["question_lang"],
                    "answers": answers,
                    "arms": arms,
                }
                for r, arms, answers in zip(rows, raw[name], refs, strict=True)
            ],
        }
    inspect(data, prior)
    persist(WORK / "priority.json", data)
    return data, views


def audit(local=False):
    data, views = build()
    require(
        sha(SNAPSHOT) == sha(WORK / "priority.json"),
        "Rebuilt priority evidence changed",
    )
    print(
        "PASS · independent SQL span audit",
        2 * sum(len(x["rows"]) for x in data["cohorts"].values()),
        "predictions",
    )
    if local:
        from kipimo.__main__ import save
        from kipimo.report import render

        dest = WORK / "local.html"
        render(save("candidate"), save("repair"), dest, priority_local=views)
        print("Private source text and predictions · keep local", dest)
