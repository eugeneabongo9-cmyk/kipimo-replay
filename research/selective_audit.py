"""Separate v4 checks of rank order, SQLite spans, model arithmetic and policy totals."""

import hashlib
import json
import math
import sqlite3
from contextlib import closing
from pathlib import Path


def check(ok, msg):
    if not ok:
        raise ValueError(msg)


def digest(text):
    return hashlib.sha256(text.encode("utf8")).hexdigest()


def independent_labels(raw, path, labels):
    import pyarrow.parquet as pq

    from .selective_run import TRAIN

    index = {r["id"]: r for r in raw}
    docs = {digest(r["context"]): r["context"] for r in raw}
    ref = pq.read_table(
        TRAIN, columns=["id", "answers"], filters=[("id", "in", list(index))]
    ).to_pylist()
    events = json.loads(path.read_text())
    check(
        len(index) == len(docs) == len(labels) == len(ref) == len(events)
        and set(index) == {e["id"] for e in events} == {r["id"] for r in ref},
        "Duplicate or missing key",
    )
    with closing(sqlite3.connect(":memory:")) as db:
        db.create_function("strip", 1, lambda x: x.strip() if x else None)
        db.executescript("""
          CREATE TABLE docs(doc TEXT PRIMARY KEY, body TEXT);
          CREATE TABLE refs(q TEXT, doc TEXT, ref TEXT);
          CREATE INDEX by_q ON refs(q, doc);
          CREATE TABLE observed(q TEXT, feature INTEGER, doc TEXT, i INT, length INT, reported INT,
                                PRIMARY KEY(q,feature));
        """)
        db.executemany("INSERT INTO docs VALUES (?,?)", docs.items())
        db.executemany(
            "INSERT INTO refs VALUES (?,?,?)",
            (
                (r["id"], digest(index[r["id"]]["context"]), v.strip())
                for r in ref
                for v in r["answers"]["text"]
            ),
        )
        for e, claims in zip(events, labels, strict=True):
            target = digest(index[e["id"]]["context"])
            orders = e["orders"]
            check(
                len(orders) == 2 and len(orders[1]) == 3 and len(orders[0]) <= 3,
                "Bad ranking size",
            )
            for ranked in orders:
                check(
                    len({d for d, _ in ranked}) == len(ranked)
                    and all(
                        d in docs and type(s) in (float, int) and math.isfinite(s)
                        for d, s in ranked
                    )
                    and sorted(ranked, key=lambda x: (-x[1], x[0])) == ranked,
                    "Bad rank order or unknown source",
                )
            cache = {}
            check(len(e["runs"]) == len(claims) == 4, "Missing trial")
            for i, (trial, claim) in enumerate(zip(e["runs"], claims, strict=True)):
                valid = [
                    [v for v in rank if i < 2 or v[0] != target] for rank in orders
                ]
                ranked = valid[i % 2]
                if not ranked:
                    check(trial is None and claim is None, "Empty source claim")
                    continue
                check(
                    trial is not None and claim is not None, "Missing span prediction"
                )
                doc, score = ranked[0]
                gap = score - ranked[1][1] if len(ranked) > 1 else 0
                agree = int(bool(valid[0]) and valid[0][0][0] == valid[1][0][0])
                check(
                    trial["doc"] == doc
                    and trial["x"][:4] == [i % 2, score, gap, agree],
                    "Retrieval evidence drift",
                )
                entry = (trial["span"], trial["x"][4:])
                check(
                    cache.setdefault(doc, entry) == entry,
                    "Repeated reader input changed",
                )
                l, r = trial["span"]
                check(
                    0 <= l < r <= len(docs[doc])
                    and abs(math.log(r - l) - trial["x"][6]) < 1e-10,
                    "Invalid support",
                )
                db.execute(
                    "INSERT INTO observed VALUES (?,?,?,?,?,?)",
                    (e["id"], i, doc, l + 1, r - l, claim[1]),
                )
        mismatch = db.execute("""
            SELECT count(*) FROM observed o JOIN docs d USING(doc)
            WHERE reported != EXISTS (
              SELECT 1 FROM refs g WHERE o.q=g.q AND o.doc=g.doc
              AND strip(substr(d.body,o.i,o.length))=g.ref)
        """).fetchone()[0]
        check(not mismatch, "SQL support score mismatch")


def verify_policy(features, model, packed, chosen=None):
    def apply(data, m):
        return m["bias"] + math.fsum(
            (x - u) * w / v
            for x, u, v, w in zip(
                data, m["center"], m["scale"], m["weights"], strict=True
            )
        )

    for lang, block in features.items():
        for raw, row in zip(block, packed[lang], strict=True):
            for trial, score in zip(raw, row, strict=True):
                if trial is None:
                    check(score is None, "Missing source with confidence")
                    continue
                x, y = trial
                a = apply(x, model["fit"])
                b = apply([a], model["scale"])
                check(
                    score
                    == [y, *(round(1000000 / (1 + math.exp(-s))) for s in [a, b])],
                    "Independent probability disagrees",
                )
    if chosen is not None:
        # Independent enumeration from high to low, overwriting on ties.
        best = -1
        winner = None
        for t in range(1000000, -1, -50000):
            score = 0
            feasible = True
            for items in packed.values():
                for j in [0, 1]:
                    clean = [r[j] for r in items if r[j] and r[j][2] >= t]
                    feasible &= len(clean) >= math.ceil(len(items) * 0.8)
                    score += sum(r[0] for r in clean) + sum(
                        r[j + 2] is None or r[j + 2][2] < t for r in items
                    )
            if feasible and score >= best:
                best, winner = score, t
        check(
            winner is not None and winner == chosen,
            "Policy differs from independent threshold search",
        )


def recount(groups, summary):
    """Read the compact snapshot independently. Compare every branch to the published cells."""
    check(set(groups) == set(summary["languages"]) == {"en", "sw"}, "Language set")
    with closing(sqlite3.connect(":memory:")) as db:
        db.executescript("""
           CREATE TABLE predictions(language, family, retriever, withdrawn, supported, ppm,
                                    PRIMARY KEY(language,family,retriever,withdrawn));
           CREATE TABLE policies(policy PRIMARY KEY, threshold);
        """)
        db.executemany(
            "INSERT INTO policies VALUES (?,?)",
            [
                ("0", 0),
                ("1", summary["threshold_ppm"]),
                ("fixed", 500000),
                ("never", 1000001),
            ],
        )
        for l, rows in groups.items():
            for i, row in enumerate(rows):
                check(len(row) == 4, "Missing retrieval")
                db.executemany(
                    "INSERT INTO predictions VALUES (?,?,?,?,?,?)",
                    [
                        (l, i, j % 2, j // 2, p[0] if p else 0, p[2] if p else None)
                        for j, p in enumerate(row)
                    ],
                )
        db.execute("PRAGMA query_only=ON")
        totals = db.execute(
            Path(__file__).with_name("selective.sql").read_text()
        ).fetchall()
        check(len(totals) == 16, "Incomplete audit")
        for lang, r, policy, n, a, b, c, d in totals:
            info = summary["languages"][lang]
            if policy in ("fixed", "never"):
                if r == 0:
                    continue
                cell = info[policy]
            else:
                cell = info["cells"][str(r) + policy]
            check(
                (n, a, b, c, d, a - b, a + c)
                == (
                    cell["n"] * 2,
                    cell["intact_answers"],
                    cell["intact_correct"],
                    cell["removed_quotes"],
                    cell["success"],
                    cell["intact_wrong"],
                    cell["quotes"],
                ),
                "SQL policy disagreement",
            )
        for lang, info in summary["languages"].items():
            cells = info["cells"]
            check(
                info["total"]
                == info["search"] + info["policy"] + info["interaction"]
                == cells["11"]["success"] - cells["00"]["success"],
                "Effect identity",
            )
            check(
                info["policy_with_dense"]
                == info["removed_quotes_prevented"] - info["lost_correct"],
                "Gains and losses mismatch",
            )
