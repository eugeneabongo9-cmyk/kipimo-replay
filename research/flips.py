"""Recount historical supported answers in each order of upgrade. No model calls."""

import json
import sqlite3
from contextlib import closing

from kipimo.compare import loss_pattern

from .field_report import verified


def recount(group):
    masks = group["articles"]
    order = ("00", "01", "10", "11")
    paths = ("00-11", "00-01", "01-11", "00-10", "10-11")
    cells = [
        dict(zip(order, map(int, format(int(h, 16), "04b"))))
        for word in masks
        for h in word
    ]
    result = {}
    with closing(sqlite3.connect(":memory:")) as db:
        db.execute("CREATE TABLE cases (n INTEGER)")
        db.executemany(
            "INSERT INTO cases VALUES (?)",
            ((int(h, 16),) for word in masks for h in word),
        )
        bits = {"00": 8, "10": 2, "01": 4, "11": 1}
        for path in paths:
            a, b = path.split("-")
            gained = sum(row[a] < row[b] for row in cells)
            lost = [row for row in cells if row[a] > row[b]]
            base = sum(row[a] for row in cells)
            end = sum(row[b] for row in cells)
            row = db.execute(
                """SELECT SUM((n&?1)=0 AND (n&?2)!=0),
                    SUM((n&?1)!=0 AND (n&?2)=0),SUM((n&?1)!=0),SUM((n&?2)!=0)
                    FROM cases""",
                (bits[a], bits[b]),
            ).fetchone()
            if row != (gained, len(lost), base, end) or end - base != gained - len(
                lost
            ):
                raise ValueError("Flip audit disagrees")
            result[path] = {
                "n": len(cells),
                "baseline": base,
                "correct": end,
                "gains": gained,
                "losses": len(lost),
            }
            if path == "00-11":
                patterns = {
                    k: 0
                    for k in (
                        "restore_search",
                        "restore_reader",
                        "either_rollback",
                        "restore_both",
                    )
                }
                for item in lost:
                    patterns[loss_pattern(item)] += 1
                sql = db.execute(
                    "SELECT n,count(*) FROM cases WHERE n IN (8,10,12,14) GROUP BY n"
                ).fetchall()
                if [
                    patterns[k]
                    for k in (
                        "restore_both",
                        "restore_reader",
                        "restore_search",
                        "either_rollback",
                    )
                ] != [dict(sql).get(k, 0) for k in (8, 10, 12, 14)]:
                    raise ValueError("Rollback decomposition drift")
                result[path]["rollback"] = patterns
    return result


def report():
    snapshot = verified()
    return {lang: recount(raw) for lang, raw in snapshot["qa"].items()}


if __name__ == "__main__":
    print(json.dumps(report(), indent=2, sort_keys=True))
