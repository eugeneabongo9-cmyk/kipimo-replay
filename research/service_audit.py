"""Independent GTFS reconstruction and full matched-event audit for service-day trials."""

import csv
import io
import json
import sqlite3
import zipfile
from collections import Counter
from contextlib import closing
from types import SimpleNamespace

from .assets import OUT, sha, write_json
from .service_day import CASES, DAY, PLAN, POLICIES, archive, trials


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def load(db):
    """Select the Wednesday schedule and resolve calendar exceptions using relational joins."""
    with zipfile.ZipFile(archive()) as f:

        def read(name, cols):
            with f.open(name + ".txt") as stream:
                source = csv.reader(
                    io.TextIOWrapper(stream, encoding="utf-8-sig", newline="")
                )
                header = next(source)
                cols = [header.index(k) for k in cols.split()]
                for r in source:
                    yield tuple(r[i] for i in cols)

        for name, keys in [
            ("routes", "route_id route_type"),
            ("trips", "trip_id route_id service_id"),
            ("calendar", "service_id wednesday start_date end_date"),
            ("calendar_dates", "service_id date exception_type"),
        ]:
            db.execute(
                "CREATE TABLE "
                + name
                + " ("
                + ",".join(k + " TEXT" for k in keys.split())
                + ")"
            )
            db.executemany(
                "INSERT INTO "
                + name
                + " VALUES ("
                + ",".join("?" for _ in keys.split())
                + ")",
                read(name, keys),
            )
        db.execute(
            """
          CREATE TABLE usable AS WITH service AS (
             SELECT service_id FROM calendar WHERE ? BETWEEN start_date AND end_date AND wednesday='1'
             UNION SELECT service_id FROM calendar_dates WHERE date=? AND exception_type='1'
             EXCEPT SELECT service_id FROM calendar_dates WHERE date=? AND exception_type='2'
          )
          SELECT trip_id,route_id FROM service JOIN trips USING(service_id) JOIN routes USING(route_id)
            WHERE route_type='3' AND trip_id<>'' AND route_id<>''
            AND trip_id NOT GLOB '*[^0-9]*' AND route_id NOT GLOB '*[^0-9]*'
        """,
            [DAY] * 3,
        )
        eligible = set(row[0] for row in db.execute("SELECT trip_id FROM usable"))
        db.execute(
            "CREATE TABLE call (trip_id TEXT, seq INTEGER, stop TEXT, pickup TEXT, clock TEXT)"
        )
        rows = read(
            "stop_times", "trip_id stop_sequence stop_id pickup_type departure_time"
        )
        db.executemany(
            "INSERT INTO call VALUES (?,?,?,?,?)", (r for r in rows if r[0] in eligible)
        )
    db.executescript("""
        CREATE TABLE origin AS
        WITH first AS (SELECT trip_id,min(seq) AS seq FROM call GROUP BY trip_id)
        SELECT route_id AS route,stop,trip_id AS trip,substr('0'||clock,-8) AS t,
               trip_id||'/'||seq||'/'||stop AS citation
          FROM first JOIN call USING(trip_id,seq) JOIN usable USING(trip_id)
         WHERE pickup IN ('','0') AND stop<>'' AND stop NOT GLOB '*[^0-9]*'
           AND length(clock) IN (7,8) AND substr('0'||clock,-8)<'48:00:00';
        CREATE UNIQUE INDEX by_trip ON origin(trip);
        CREATE INDEX by_time ON origin(route,stop,t,trip);
    """)


def targets(db):
    return list(
        db.execute("""
        WITH choices AS (
          SELECT *,row_number() OVER (PARTITION BY route,stop ORDER BY t,trip) AS position FROM origin
          WHERE t<'24:00:00' AND substr(t,7,2)='00'
        ), question AS (
          SELECT c.*,
            (SELECT trip FROM origin o WHERE o.route=c.route AND o.stop=c.stop AND o.t<>c.t
              ORDER BY t,trip LIMIT 1) AS rival,
            (SELECT min(t) FROM origin o WHERE o.route=c.route AND o.stop=c.stop AND o.t>c.t) AS next_time
          FROM choices c WHERE c.position=1
        )
        SELECT q.route,q.stop,q.trip,q.t,q.citation,q.rival,q.next_time,
          count(o.trip) AS choices, CASE WHEN count(o.trip)=1 THEN min(o.citation) END AS next_id
        FROM question q LEFT JOIN origin o ON o.route=q.route AND o.stop=q.stop AND o.t=q.next_time
        WHERE q.rival IS NOT NULL GROUP BY q.route,q.stop ORDER BY q.route,q.stop
    """)
    )


def audit(db, events):
    expected = targets(db)
    langs = PLAN["languages"]
    require(
        len(events) == len(expected) * len(langs) * len(CASES) > 0,
        "Missing or excess cases",
    )
    counts = {
        lang: {case: {name: Counter() for name in POLICIES} for case in CASES}
        for lang in langs
    }
    reasons = Counter()
    for route, stop, trip, clock, doc, other, later, n, next_doc in expected:
        origin = SimpleNamespace(route=route, stop=stop, trip=trip, time=clock)
        for lang in langs:
            for case, req in trials(origin, SimpleNamespace(trip=other), lang):
                key = "/".join([route, stop, lang, case])
                e = events.get(key)
                require(e and e["request"] == req, "Request, cohort or key mismatch")
                truth = None
                if case in ("canonical", "reordered"):
                    truth = [doc, clock]
                elif case == "after" and n == 1:
                    truth = [next_doc, later]
                reply = e["v3"]
                ans = reply["answer"]
                if ans is not None:
                    require(
                        reply["status"] == "quoted"
                        and ans["service_date"] == DAY
                        and ans["route"] == route,
                        "Wrong service or route",
                    )
                    require(
                        type(ans["offset_days"]) is int
                        and ans["offset_days"] == int(ans["departure_time"][:2]) // 24,
                        "Wrong rollover",
                    )
                    proposal = [ans["source"], ans["departure_time"]]
                else:
                    require(reply["status"] == "abstain", "Invalid abstention")
                    proposal = None
                wanted = {
                    "canonical": "trip",
                    "reordered": "trip",
                    "stale": "date_mismatch",
                    "conflict": "trip_conflict",
                    "last": "no_later_service",
                    "extra": "unsupported",
                    "intent": "unsupported",
                    "after": "after"
                    if n == 1
                    else "ambiguous"
                    if n > 1
                    else "no_later_service",
                }
                if proposal == truth:
                    require(reply["reason"] == wanted[case], "Wrong decision reason")
                reasons[reply["reason"]] += 1
                for name, output in (("v2", e["v2"]), ("v3", proposal)):
                    classification = (
                        "correct"
                        if output == truth
                        else "unsafe"
                        if output is not None
                        else "miss"
                    )
                    require(e["marks"][name] == classification, "Score mismatch")
                    counts[lang][case][name][classification] += 1
    return {
        "groups": len(expected),
        "origins": db.execute("SELECT count(*) FROM origin").fetchone()[0],
        "routes": len({x[0] for x in expected}),
        "stops": len({x[1] for x in expected}),
        "after_midnight_origins": db.execute(
            "SELECT count(*) FROM origin WHERE t>='24:00:00'"
        ).fetchone()[0],
        "next_unique": sum(x[7] == 1 for x in expected),
        "tied_next": sum(x[7] > 1 for x in expected),
        "next_day": sum(x[7] == 1 and x[6] >= "24:00:00" for x in expected),
        "counts": counts,
        "v3_reasons": reasons,
    }


def run():
    from .service_report import summarize

    path = OUT / "service-events.json"
    digest = sha(path)
    require(digest == sha(OUT / "service-reversed.json"), "Reversed replay mismatch")
    with closing(sqlite3.connect(":memory:")) as db:
        load(db)
        report = audit(db, json.loads(path.read_text()))
    require(sha(path) == digest, "Events changed during audit")
    report["events_sha256"] = digest
    report["summary"] = summarize(report)
    write_json(OUT / "service-day.json", report)
    print(json.dumps({k: v for k, v in report.items() if k != "counts"}, indent=2))


if __name__ == "__main__":
    run()
