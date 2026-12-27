"""Exploratory cross-check at every valid second directly around scheduled origins."""

import hashlib
import json
import sqlite3
from collections import Counter
from contextlib import closing

from .assets import OUT, write_json
from .service_audit import load, require
from .service_day import DAY, day_table

EDGES = """
WITH shifted AS (
    SELECT DISTINCT route,stop,
      3600*cast(substr(t,1,2) AS INTEGER)+60*cast(substr(t,4,2) AS INTEGER)+
       cast(substr(t,7,2) AS INTEGER)+delta AS second
    FROM origin CROSS JOIN (SELECT -1 delta UNION ALL SELECT 0 UNION ALL SELECT 1)
), clocks AS (
    SELECT route,stop,printf('%02d:%02d:%02d',second/3600,(second%3600)/60,second%60) AS cutoff
    FROM shifted WHERE second BETWEEN 0 AND 172799
), winners AS (
    SELECT c.*,(SELECT min(t) FROM origin o
        WHERE o.route=c.route AND o.stop=c.stop AND o.t>c.cutoff) AS first
    FROM clocks c
)
SELECT w.route,w.stop,w.cutoff,o.t,count(o.trip),min(o.citation)
FROM winners w LEFT JOIN origin o ON o.route=w.route AND o.stop=w.stop AND o.t=w.first
GROUP BY w.route,w.stop,w.cutoff ORDER BY w.route,w.stop,w.cutoff
"""


def compare(schedule, db):
    counts = Counter()
    signature = hashlib.sha256()
    for route, stop, cutoff, clock, n, source in db.execute(EDGES):
        expected = (
            None
            if n != 1
            else {
                "source": source,
                "route": route,
                "departure_time": clock,
                "service_date": DAY,
                "offset_days": int(clock[:2]) // 24,
            }
        )
        reason = "after" if n == 1 else "ambiguous" if n else "no_later_service"
        for lang, question in (
            (
                "en",
                f"After {cutoff}, when is the next bus on route {route} from stop {stop}?",
            ),
            ("sw", f"Njia {route} kituo {stop} baada ya {cutoff}?"),
        ):
            value = schedule.resolve(
                {
                    "language": lang,
                    "service_date": DAY,
                    "snapshot_date": DAY,
                    "question": question,
                    "trip": None,
                }
            )
            require(
                value
                == {
                    "status": "quoted" if n == 1 else "abstain",
                    "reason": reason,
                    "answer": expected,
                },
                f"Boundary mismatch on {route}/{stop}/{cutoff}/{lang}",
            )
            counts[reason] += 1
            if n == 1 and clock >= "24:00:00":
                counts["next_day"] += 1
            signature.update(
                (
                    json.dumps([lang, route, stop, cutoff, value], sort_keys=True)
                    + "\n"
                ).encode()
            )
    require(
        counts["after"] > 0 and counts["no_later_service"] > 0, "Empty boundary control"
    )
    return {
        "counts": dict(counts),
        "events_sha256": signature.hexdigest(),
        "total": counts["after"] + counts["no_later_service"] + counts["ambiguous"],
    }


if __name__ == "__main__":
    schedule = day_table()
    with closing(sqlite3.connect(":memory:")) as db:
        load(db)
        result = compare(schedule, db)
    write_json(OUT / "boundaries.json", result)
    print(result)
