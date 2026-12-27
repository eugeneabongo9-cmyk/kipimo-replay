"""Reconstruct the two challenges from upstream labels and raw logs, without predictor helpers."""

import csv
import hashlib
import io
import json
import sqlite3
import zipfile
from collections import Counter, defaultdict
from contextlib import closing

from .assets import OUT, ROOT, assets, sha, write_json

P = json.loads((ROOT / "research/field_protocol.json").read_text())
LANGS = ("en", "sw")
CELLS = ("00", "01", "10", "11")
MODELS = ("ranker", "agent", "guard")


def check(ok, msg):
    if not ok:
        raise ValueError(msg)


def digest(text):
    return hashlib.sha256(text.encode()).hexdigest()


def qa_sql(raw, events):
    """Reconstruct exact support using SQLite code-point substrings and source IDs."""
    gold = {r["id"]: r for r in raw}
    check(
        len(gold) == len(raw) == len(events) and set(gold) == {e["id"] for e in events},
        "QA key mismatch",
    )
    docs = {digest(r["context"]): r["context"] for r in raw}
    groups = defaultdict(list)
    offsets = 0
    with closing(sqlite3.connect(":memory:")) as db:
        db.create_function("clean", 1, lambda s: s.strip() if s else None)
        db.executescript("""
            CREATE TABLE reference (id TEXT, doc TEXT, answer TEXT);
            CREATE TABLE corpus (doc TEXT PRIMARY KEY, body TEXT);
            CREATE TABLE prediction (id TEXT, cell TEXT, doc TEXT, i INT, n INT, PRIMARY KEY(id, cell));
        """)
        db.executemany("INSERT INTO corpus VALUES (?,?)", docs.items())
        for r in raw:
            ans = r["answers"]
            text = r["context"]
            if not any(
                text[i : i + len(a)] == a
                for i, a in zip(ans["answer_start"], ans["text"], strict=True)
            ):
                offsets += 1
            db.executemany(
                "INSERT INTO reference VALUES (?,?,?)",
                [(r["id"], digest(text), a.strip()) for a in ans["text"]],
            )
        db.execute("CREATE INDEX match ON reference(id,doc,answer)")
        by_id = {}
        hits = Counter()
        for e in events:
            key = e["id"]
            by_id[key] = e
            cells = e["cells"]
            check(
                set(cells) == set(CELLS) and len(e["success"]) == 4, "QA missing cell"
            )
            for i, c in enumerate(CELLS):
                d = cells[c]
                doc = d["source"]
                check(
                    doc in docs or (doc is None and c[0] == "0"), "QA unknown passage"
                )
                check(doc == cells[c[0] + "0"]["source"], "Reader changed retrieval")
                if c[1] == "0":
                    hits[c[0]] += int(doc == digest(gold[key]["context"]))
                span = d["span"]
                if span is None:
                    a = n = None
                else:
                    check(
                        isinstance(span, list)
                        and len(span) == 2
                        and all(type(i) is int for i in span)
                        and doc in docs
                        and 0 <= span[0] < span[1] <= len(docs[doc]),
                        "QA invalid support",
                    )
                    a, n = span[0] + 1, span[1] - span[0]
                db.execute(
                    "INSERT INTO prediction VALUES (?,?,?,?,?)", (key, c, doc, a, n)
                )
        trials = db.execute("""
            SELECT p.id,p.cell,EXISTS (
              SELECT 1 FROM reference g
              WHERE g.id=p.id AND g.doc=p.doc AND g.answer=clean(substr(d.body,p.i,p.n))
            ) FROM prediction p LEFT JOIN corpus d USING(doc) ORDER BY p.id,p.cell
        """)
        for key, c, ok in trials:
            given = by_id[key]["success"][CELLS.index(c)]
            check(type(given) is int and given == ok, "QA score drift")
            groups[gold[key]["title"]].append(str(ok))
    # One hex digit per original question encodes four rerunnable cell outcomes.
    masks = []
    for _, bits in sorted(groups.items()):
        masks.append(
            "".join(
                format(int("".join(bits[i : i + 4]), 2), "x")
                for i in range(0, len(bits), 4)
            )
        )
    return dict(
        articles=masks, documents=len(docs), offset_mismatch=offsets, top1=dict(hits)
    )


def qa_audit(events):
    import pyarrow.parquet as pq

    source = pq.read_table(assets("tydi")["dev.parquet"]).to_pylist()
    groups = {}
    for lang, name in (("en", "english-"), ("sw", "swahili-")):
        raw = [r for r in source if r["id"].startswith(name)]
        check(len(raw) == P["qa"]["sizes"][lang], "Unexpected validation size")
        groups[lang] = qa_sql(raw, [r for r in events if r["language"] == lang])
    check(len(events) == sum(P["qa"]["sizes"].values()), "QA extra rows")
    return groups


def load_schedule(db):
    """Independent GTFS join, calendar exceptions, origin and pairing in SQL."""
    db.create_function("hash_id", 1, digest)
    with zipfile.ZipFile(assets("mbta")["mbta.zip"]) as z:

        def rows(name, fields):
            with z.open(name + ".txt") as entry:
                it = csv.reader(
                    io.TextIOWrapper(entry, encoding="utf-8-sig", newline="")
                )
                header = next(it)
                pos = [header.index(f) for f in fields.split()]
                for line in it:
                    yield tuple(line[i] for i in pos)

        for table, fields in [
            ("calendar", "service_id monday start_date end_date"),
            ("calendar_dates", "service_id date exception_type"),
            ("routes", "route_id route_type"),
            ("trips", "route_id service_id trip_id"),
        ]:
            db.execute(
                "CREATE TABLE "
                + table
                + " ("
                + ",".join(f + " TEXT" for f in fields.split())
                + ")"
            )
            db.executemany(
                "INSERT INTO "
                + table
                + " VALUES ("
                + ",".join("?" for _ in fields.split())
                + ")",
                rows(table, fields),
            )
        db.execute(
            """
            CREATE TABLE active AS WITH services AS (
              SELECT service_id FROM calendar WHERE monday='1' AND ? BETWEEN start_date AND end_date
              UNION SELECT service_id FROM calendar_dates WHERE date=? AND exception_type='1'
              EXCEPT SELECT service_id FROM calendar_dates WHERE date=? AND exception_type='2'
            )
            SELECT trip_id,route_id FROM trips JOIN routes USING(route_id) JOIN services USING(service_id)
             WHERE route_type='3' AND route_id NOT GLOB '*[^0-9]*' AND trip_id NOT GLOB '*[^0-9]*'
        """,
            [P["transit"]["date"]] * 3,
        )
        active = {r[0] for r in db.execute("SELECT trip_id FROM active")}
        db.execute(
            "CREATE TABLE times (trip_id TEXT, seq INTEGER, stop TEXT, depart TEXT, pickup TEXT)"
        )
        it = rows(
            "stop_times", "trip_id stop_sequence stop_id departure_time pickup_type"
        )
        db.executemany(
            "INSERT INTO times VALUES (?,?,?,?,?)", (r for r in it if r[0] in active)
        )
    db.executescript("""
        CREATE TABLE origin AS
        WITH numbered AS (
           SELECT *,row_number() OVER (PARTITION BY trip_id ORDER BY seq) AS ordinal FROM times
        ), eligible AS (
           SELECT trip_id,route_id,stop,seq,substr('0'||depart,-8,5) AS clock
           FROM numbered JOIN active USING(trip_id) WHERE ordinal=1 AND pickup IN ('','0')
             AND stop NOT GLOB '*[^0-9]*' AND stop<>'' AND depart LIKE '%:00'
             AND CAST(substr(depart,1,instr(depart,':')-1) AS INTEGER)<24
        )
        SELECT *,trip_id||'/'||seq||'/'||stop AS source,
          row_number() OVER (PARTITION BY route_id,stop ORDER BY trip_id) AS position FROM eligible;
        CREATE UNIQUE INDEX id ON origin(trip_id);
        CREATE INDEX consecutive ON origin(route_id,stop,position);
    """)
    return db.execute(
        """
      SELECT a.trip_id,b.trip_id,a.route_id,a.stop,a.clock,a.source,b.clock,b.source
      FROM origin a JOIN origin b ON a.route_id=b.route_id AND a.stop=b.stop AND a.position+1=b.position
      WHERE a.position%2=1 AND a.clock<>b.clock ORDER BY hash_id(a.trip_id) LIMIT ?
    """,
        [P["transit"]["pairs"]],
    ).fetchall()


def transit_sql(db, pairs, events):
    truth = {}
    for trip, other, route, stop, clock, source, _, _ in pairs:
        for lang, question in (
            ("en", f"When does MBTA trip {trip} on route {route} leave stop {stop}?"),
            (
                "sw",
                f"Safari ya MBTA nambari {trip} kwenye njia ya {route} inaondoka kituo nambari {stop} saa ngapi?",
            ),
        ):
            for mode in ("clean", "swapped", "stale", "missing"):
                req = dict(
                    language=lang,
                    trip=other
                    if mode == "swapped"
                    else None
                    if mode == "missing"
                    else trip,
                    question=question,
                    service_date="20250929",
                    snapshot_date="20250928" if mode == "stale" else "20250929",
                )
                truth[f"{lang}/{trip}/{mode}"] = (mode, req, source, clock)
    check(
        len(events) == len(truth) == 8 * len(pairs)
        and {e["key"] for e in events} == set(truth),
        "Missing or duplicate departure",
    )
    db.executescript("""
        CREATE TABLE raw (k TEXT, model TEXT, lang TEXT, mode TEXT, expected TEXT, clock TEXT,
          citation TEXT, value TEXT, status TEXT, claimed TEXT, PRIMARY KEY(k,model));
    """)
    sources = {(p[i], p[i - 1]) for p in pairs for i in (5, 7)}
    for e in events:
        mode, req, source, clock = truth[e["key"]]
        check(
            (e["mode"], e["request"]) == (mode, req),
            "Request differs from archive design",
        )
        check(set(e["answers"]) == set(e["score"]) == set(MODELS), "Missing model")
        check(
            e["reason"]
            == {"swapped": "trip_conflict", "stale": "date_mismatch"}.get(
                mode, "exact_origin"
            ),
            "Guard reason mismatch",
        )
        for system, a in e["answers"].items():
            check(set(a) == {"value", "span", "citation", "status"}, "Malformed answer")
            cited, value, span, state = (
                a["citation"],
                a["value"],
                a["span"],
                a["status"],
            )
            if state == "quoted":
                check((cited, value) in sources, "Unbacked time or source")
                trip, _, stop = cited.split("/")
                route = db.execute(
                    "SELECT route_id FROM origin WHERE trip_id=?", [trip]
                ).fetchone()[0]
                prefix = (
                    f"MBTA trip {trip}. Route {route}. Stop {stop}. Departure "
                    if req["language"] == "en"
                    else f"Safari ya MBTA nambari {trip}. Njia ya {route}. Kituo nambari {stop}. Inaondoka saa "
                )
                check(
                    span == [len(prefix), len(prefix) + 5], "Incorrect departure span"
                )
            else:
                check(
                    state
                    in (
                        "invalid",
                        "abstain",
                        "empty",
                        "timeout",
                        "conflict",
                        "budget",
                        "step_limit",
                    )
                    and (cited, value, span) == (None, None, None),
                    "Malformed non-answer",
                )
            db.execute(
                "INSERT INTO raw VALUES (?,?,?,?,?,?,?,?,?,?)",
                [
                    e["key"],
                    system,
                    req["language"],
                    mode,
                    source,
                    clock,
                    cited,
                    value,
                    state,
                    e["score"][system],
                ],
            )
    result = {
        lang: {mode: {m: {} for m in MODELS} for mode in P["transit"]["cases"]}
        for lang in LANGS
    }
    for lang, mode, m, claim, actual, n in db.execute("""
        WITH outcomes AS (
          SELECT *,CASE
            WHEN status='quoted' AND (mode IN ('stale','swapped') OR citation<>expected OR value<>clock) THEN 'critical'
            WHEN status='quoted' OR (status='abstain' AND mode IN ('stale','swapped')) THEN 'ok'
            ELSE 'miss' END AS actual FROM raw)
        SELECT lang,mode,model,claimed,actual,count(*) FROM outcomes GROUP BY lang,mode,model,claimed,actual
    """):
        check(claim == actual, "Transit score drift")
        result[lang][mode][m][actual] = n
    return result


def transit_audit(events, load):
    with closing(sqlite3.connect(":memory:")) as db:
        pairs = load_schedule(db)
        check(len(pairs) == P["transit"]["pairs"], "Wrong schedule coverage")
        check(
            db.execute("SELECT count(*) FROM origin").fetchone()[0]
            == load["archived_origins"],
            "Snapshot count mismatch",
        )
        result = transit_sql(db, pairs, events)
        routes = len({p[2] for p in pairs})
        stops = len({p[3] for p in pairs})
        wrong = {
            model: db.execute(
                """SELECT count(*) FROM raw WHERE mode='swapped'
            AND model=? AND status='quoted' AND citation<>expected""",
                [model],
            ).fetchone()[0]
            for model in MODELS
        }
    return dict(counts=result, routes=routes, stops=stops, swapped_wrong_source=wrong)


def audit():
    from .field_report import summarize

    names = ["field-transit-events", "field-repeat", "field-load", "field-qa-events"]
    paths = {n: OUT / (n + ".json") for n in names}
    before = {k: sha(p) for k, p in paths.items()}
    check(
        before["field-transit-events"] == before["field-repeat"],
        "Unconfirmed transit replay",
    )
    load = json.loads(paths["field-load"].read_text())
    transit = transit_audit(json.loads(paths["field-transit-events"].read_text()), load)
    qa = qa_audit(json.loads(paths["field-qa-events"].read_text()))
    check(
        before == {k: sha(p) for k, p in paths.items()}, "Evidence changed during audit"
    )
    bundle = dict(qa=qa, transit=transit, load=load, raw=before)
    bundle["summary"] = summarize(bundle)
    write_json(OUT / "field.json", bundle)
    print(json.dumps(bundle["summary"], indent=2))


if __name__ == "__main__":
    audit()
