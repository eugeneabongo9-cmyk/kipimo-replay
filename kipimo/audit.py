"""Independent audit for the frozen fixture. No imports from the producer."""

import argparse
import hashlib
import json
import sqlite3
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
DATA = HERE.parent / "fixtures"
# Manually derived, ordered 00, 10, 01, 11. The fixture is a known control.
CONTROL = {
    "candidate": {"en": [3, 3, 7, 7], "sw": [8, 6, 8, 6]},
    "repair": {"en": [3, 3, 7, 7], "sw": [8, 8, 8, 8]},
}


def require(test, message):
    if not test:
        raise ValueError(message)


def unique(pairs):
    result = {}
    for k, v in pairs:
        require(k not in result, f"duplicate JSON key {k}")
        result[k] = v
    return result


def audit(obj, variant):
    require(
        set(obj)
        == {
            "schema",
            "variant",
            "fixture_sha256",
            "events",
            "counts",
            "regressions",
            "decision",
        },
        "report fields",
    )
    require(
        obj["schema"] == "kipimo.fixture.v1" and obj["variant"] == variant,
        "wrong schema or variant",
    )
    raw = [
        (DATA / name).read_bytes()
        for name in ("timetables.json", "questions.json", "gold.json")
    ]
    require(
        hashlib.sha256(b"".join(raw)).hexdigest() == obj["fixture_sha256"],
        "stale input digest",
    )
    documents, queries, gold = [json.loads(b, object_pairs_hook=unique) for b in raw]
    corpus = {d: (lang, text) for d, lang, text in documents}
    locales = {q: lang for q, lang, _ in queries}
    require(
        len(corpus) == len(documents) == 16
        and set(locales) == set(gold)
        and len(locales) == len(queries) == 16,
        "fixture manifest",
    )
    db = sqlite3.connect(":memory:")
    try:
        db.executescript("""
            CREATE TABLE question(id TEXT PRIMARY KEY, lang TEXT, gold_time TEXT, gold_doc TEXT);
            CREATE TABLE prediction(id TEXT, cell TEXT, answer TEXT, citation TEXT,
                                    PRIMARY KEY (id, cell));
        """)
        for q, lang in locales.items():
            db.execute("INSERT INTO question VALUES (?,?,?,?)", (q, lang, *gold[q]))
        hits = {}
        cells = ["00", "10", "01", "11"]
        for row in obj["events"]:
            require(
                set(row) == {"id", "lang", "cell", "hits", "answer", "citation"},
                "trace fields",
            )
            q, c = row["id"], row["cell"]
            a, source, ids = row["answer"], row["citation"], row["hits"]
            require(
                q in locales and row["lang"] == locales[q] and c in cells, "bad key"
            )
            require(
                isinstance(ids, list)
                and len(ids) == len(set(ids)) == 2
                and all(corpus[d][0] == locales[q] for d in ids),
                "invalid passages",
            )
            require(hits.setdefault((q, c[0]), ids) == ids, "reader context mismatch")
            require(
                (a is None and source is None)
                or (
                    isinstance(a, str)
                    and len(a) == 5
                    and source == ids[0]
                    and a in corpus[source][1]
                ),
                "unbacked answer",
            )
            db.execute("INSERT INTO prediction VALUES (?,?,?,?)", (q, c, a, source))
        require(
            db.execute("SELECT count(*) FROM prediction").fetchone()[0] == 64,
            "missing paired event",
        )
        totals = {"en": {}, "sw": {}, "all": {}}
        for lang, cell, score, size in db.execute((HERE / "audit.sql").read_text()):
            require(size == (16 if lang == "all" else 8), "denominator mismatch")
            totals[lang][cell] = score
        require(totals == obj["counts"], "SQL disagrees with reported scores")
        for lang, golden in CONTROL[variant].items():
            require([totals[lang][c] for c in cells] == golden, "control drift")
        worse = sorted(x for x in ("en", "sw") if totals[x]["00"] > totals[x]["11"])
        verdict = "BLOCK_FIXTURE" if worse else "PASS_FIXTURE"
        require(
            obj["regressions"] == worse and obj["decision"] == verdict, "wrong decision"
        )
        return verdict
    finally:
        db.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("variant", choices=CONTROL)
    parser.add_argument("file", type=Path)
    args = parser.parse_args()
    try:
        data = json.loads(args.file.read_bytes(), object_pairs_hook=unique)
        decision = audit(data, args.variant)
    except (ValueError, KeyError, TypeError, IndexError, sqlite3.Error, OSError) as e:
        print(f"INVALID: {e}", file=sys.stderr)
        return 3
    print(f"SQL audit agrees with {decision} for {args.variant}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
