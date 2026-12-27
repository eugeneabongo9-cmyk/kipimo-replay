"""Independent score reconstruction. Uses no ranking, scoring or policy helpers."""

import json
import math
import sqlite3

from .assets import OUT, PROTOCOL, ROOT, assets, sha, write_json


def load(name, base=OUT):
    return json.loads((base / f"{name}.json").read_text(encoding="utf8"))


def require(ok, msg):
    if not ok:
        raise ValueError(msg)


def public_audit(lang):
    data = assets(lang)
    report = load(f"miracl-{lang}")
    events = load(f"miracl-{lang}-rankings")
    require(
        sha(OUT / f"miracl-{lang}-rankings.json") == report["rankings_sha256"],
        "rankings changed",
    )
    require(
        sha(ROOT / "research/assets.json") == report["asset_manifest"],
        "asset manifest changed",
    )
    topics = {
        s.split("\t")[0]
        for s in data[f"topics.miracl-v1.0-{lang}-dev.tsv"].read_text().splitlines()
    }
    require(
        set(events) == topics and len(events) == report["topics"], "unmatched topics"
    )
    conn = sqlite3.connect(":memory:")
    try:
        conn.create_function("gain", 1, lambda r: 1 / math.log2(1 + r))
        conn.executescript("""
    CREATE TABLE labels (q TEXT, d TEXT, PRIMARY KEY(q,d));
    CREATE TABLE results (q TEXT, d TEXT, pos INTEGER, PRIMARY KEY(q,d));
  """)
        labels = (
            r.split()
            for r in data[f"qrels.miracl-v1.0-{lang}-dev.tsv"].read_text().splitlines()
        )
        conn.executemany(
            "INSERT INTO labels VALUES (?,?)",
            [(q, d) for q, _, d, v in labels if int(v) > 0],
        )
        conn.executemany(
            "INSERT INTO results VALUES (?,?,?)",
            [(q, d, i) for q, docs in events.items() for i, d in enumerate(docs, 1)],
        )
        result = conn.execute("""
   WITH truth AS (
    SELECT q,d,row_number() OVER(PARTITION BY q ORDER BY d) AS ideal FROM labels
   ), per_topic AS (
    SELECT truth.q,
     sum(CASE WHEN pos<=10 THEN gain(pos) ELSE 0 END) /
     sum(CASE WHEN ideal<=10 THEN gain(ideal) ELSE 0 END) AS ndcg,
     avg(CASE WHEN pos<=20 THEN 1.0 ELSE 0 END) AS recall,
     max(CASE WHEN pos=1 THEN 1.0 ELSE 0 END) AS first
    FROM truth LEFT JOIN results USING(q,d) GROUP BY truth.q
   )
   SELECT count(*),avg(ndcg),avg(recall),avg(first) FROM per_topic
  """).fetchone()
    finally:
        conn.close()
    require(result[0] == len(topics), "missing qrels")
    for key, x in zip(["ndcg10", "recall20", "top1"], result[1:]):
        require(
            math.isclose(x, report["metrics"][key], abs_tol=1e-12),
            f"{lang} {key} mismatch",
        )
    require(
        load("native-" + lang)["parity_queries"] == len(topics),
        "native parity incomplete",
    )
    return result[0]


def scores(records, summary):
    require(
        len(records) == 640 and len({r["case"] for r in records}) == 640,
        "unmatched or duplicated case",
    )
    for locale in ["en", "sw"]:
        group = [r for r in records if r["lang"] == locale]
        require(
            len(group) == 320 and len({r["family"] for r in group}) == 80,
            "missing families",
        )
        for cell in ("00", "10", "01", "11", "metadata", "agent"):
            require(all(type(r[cell]) is bool for r in group), "non-boolean result")
            require(
                sum(r[cell] for r in group) == summary["counts"][locale][cell],
                "summary drift",
            )
    require(
        summary["verdict"] == "HOLD"
        and not summary["intervals"]["families"] >= PROTOCOL["min_families"],
        "incorrect synthetic decision",
    )


def validate_study():
    summary = load("study")
    records = load("study-events")
    require(
        sha(ROOT / "research/protocol.json") == summary["protocol"], "modified protocol"
    )
    scores(records, summary)
    methods = load("ablation")
    rankings = load("ablation-events")
    require(
        {q["case"] for q in rankings} == {r["case"] for r in records}
        and len(rankings) == 640,
        "unmatched ranking cases",
    )
    for l in ["en", "sw"]:
        rows = [r for r in rankings if r["language"] == l and r["target"]]
        require(
            len(rows) == methods[l]["answerable"] == 240, "bad answerable denominator"
        )
        for name in ("bm25", "dense", "rrf", "reranked"):
            positions = [
                next(
                    (
                        i
                        for i, x in enumerate(r["rankings"][name], 1)
                        if x == r["target"]
                    ),
                    999,
                )
                for r in rows
            ]
            values = {
                "top1": sum(i == 1 for i in positions),
                "recall20": sum(i <= 20 for i in positions),
                "ndcg10": sum(
                    math.log(2) / math.log(i + 1) for i in positions if i <= 10
                ),
            }
            for key, total in values.items():
                require(
                    abs(total / len(rows) - methods[l][name][key]) < 1e-12,
                    "ranking drift",
                )
    require(
        sha(OUT / "pairs.json") == load("ranker")["mining_sha256"],
        "training pair mismatch",
    )
    require(
        not {r["case"] for r in records}.intersection(r[0] for r in load("pairs")),
        "cross-split leakage",
    )
    traces = load("agent-events")
    require(
        len(traces) == len(records)
        and sum(len(r["trace"]["actions"]) for r in traces) == summary["agent_calls"],
        "agent counts",
    )
    labels = load("gold", ROOT / "fixtures")
    docs = {k: t for k, _, t in load("timetables", ROOT / "fixtures")}
    reader = load("reader")
    for cell in ["00", "01", "10", "11"]:
        group = [r for r in reader["events"] if r["cell"] == cell]
        require(
            len(group) == 16 and {r["id"] for r in group} == set(labels),
            "reader case mismatch",
        )
        for r in group:
            if r["span"] is not None:
                start, end = r["span"]
                require(
                    docs[r["source"]][start:end] == r["answer"]
                    and r["source"] == r["citation"],
                    "unsupported quote",
                )
            require(
                r["correct"]
                == (
                    r["status"] != "invalid"
                    and labels[r["id"]] == [r["answer"], r["citation"]]
                ),
                "incorrect model scoring",
            )
        for l in ["sw", "en"]:
            require(
                sum(r["correct"] for r in group if r["lang"] == l)
                == reader["summary"][cell][l],
                "reader summary drift",
            )
    return len(records)


if __name__ == "__main__":
    result = {
        "study_cases": validate_study(),
        "sql_topics": {l: public_audit(l) for l in ("sw", "en")},
    }
    print(result)
    write_json(OUT / "audit.json", result)
