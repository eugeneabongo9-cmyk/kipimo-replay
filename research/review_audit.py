"""Finite-queue design replay. Recompute v7 loss positions separately in SQLite."""

import argparse
import json
import math
import sqlite3
from contextlib import closing
from fractions import Fraction

from kipimo.review import canonical, minimum, require, upper

from .assets import ROOT, sha
from .priority import SIGNALS, SNAPSHOT, order, verified

PROTOCOL = ROOT / "research/review_protocol.json"
LOCK = "673732add806af39ebbaba2d10a523534e57584afe9c3525f4763ef3bbd7f23e"
EVIDENCE = ROOT / "evidence/review-audit.json"


def policy():
    require(sha(PROTOCOL) == LOCK, "Changed review design")
    return json.loads(PROTOCOL.read_text())


def compare(ids, losses, p):
    k = math.ceil(len(ids) * p["target_percent"] / 100)
    size = len(ids) - k
    missed = len(losses.intersection(ids[k:]))
    examples = []
    for limit in p["tolerances"]:
        draws = minimum(size, limit)
        subsequent = len(losses.intersection(ids[k : k + draws]))
        miss = Fraction(math.comb(size - missed, draws), math.comb(size, draws))
        examples.append(
            {
                "limit": limit,
                "draws": draws,
                "if_clean": upper(size, draws, 0),
                "fewer": upper(size, draws - 1, 0) if draws else None,
                "ranked_extra_found": subsequent,
                "ranked_remaining": missed - subsequent,
                "random_expected_found": round(draws * missed / size, 6),
                "random_miss_all": round(float(miss), 10),
            }
        )
    return {
        "changed": len(ids),
        "targeted": k,
        "targeted_losses": len(losses) - missed,
        "remainder": size,
        "known_remaining": missed,
        "plans": examples,
        "if_40_clean": upper(size, p["example_draws"], 0),
        "decision": "BLOCK" if losses else "HOLD",
    }


def produce(study):
    p = policy()
    runs = {}
    for name in p["studies"]:
        rows = study["cohorts"][name]["rows"]
        signals = [{k: row[k] for k in SIGNALS} for row in rows]
        losses = {
            r["id"] for r in rows if r["result"][0] == "Y" and r["result"][1] != "Y"
        }
        runs[name] = {
            mode: compare(order(signals, mode), losses, p) for mode in p["orders"]
        }
    return {
        "protocol_sha256": LOCK,
        "input_sha256": sha(SNAPSHOT),
        "production": "HOLD",
        "results": runs,
    }


def zero_probability(population, losses, draws):
    """Independent oracle via the successive conditional chance of a miss."""
    if draws > population - losses:
        return Fraction(0)
    prob = Fraction(1)
    for i in range(draws):
        prob *= Fraction(population - losses - i, population - i)
    return prob


def audit(data):
    """Check counts from raw codes, then invert the miss probability a second way."""
    raw = json.loads(SNAPSHOT.read_text())
    require(
        data["input_sha256"] == sha(SNAPSHOT)
        and data["protocol_sha256"] == LOCK
        and data["production"] == "HOLD",
        "Invalid study lineage or decision",
    )
    require(set(data["results"]) == {"search", "reader"}, "Missing study")
    checked = 0
    with closing(sqlite3.connect(":memory:")) as db:
        db.execute(
            "CREATE TABLE cases (id INTEGER PRIMARY KEY, a INTEGER,b INTEGER,kind TEXT,code TEXT)"
        )
        for name, runs in data["results"].items():
            db.execute("DELETE FROM cases")
            db.executemany(
                "INSERT INTO cases VALUES (?,?,?,?,?)",
                [
                    (r["id"], r["old"], r["new"], r["change"], r["result"])
                    for r in raw["cohorts"][name]["rows"]
                ],
            )
            require(set(runs) == {"drop", "old", "new"}, "Missing ranking")
            for mode, expr in (
                ("drop", "a-b DESC"),
                ("old", "a DESC"),
                ("new", "b ASC"),
            ):
                view = runs[mode]
                # SQL expressions are fixed above. Positions are one-based.
                query = f"""WITH ranked AS (
                    SELECT row_number() OVER (ORDER BY {expr},id) AS pos,
                           (substr(code,1,1)='Y' AND substr(code,2,1)!='Y') AS lost
                    FROM cases WHERE kind != 'same')
                    SELECT count(*), sum(lost AND pos<=:k),
                        sum(lost AND pos>:k), sum(lost AND pos>:k AND pos<=:stop) FROM ranked"""
                require(
                    [r["limit"] for r in view["plans"]] == [0, 1, 4, 9],
                    "Incomplete tolerances",
                )
                for row in view["plans"]:
                    k, n = view["targeted"], row["draws"]
                    total, hit, missed, next_hits = db.execute(
                        query, {"k": k, "stop": k + n}
                    ).fetchone()
                    size = total - k
                    require(
                        (
                            total,
                            (total + 9) // 10,
                            hit,
                            missed,
                            size,
                            next_hits,
                            missed - next_hits,
                        )
                        == (
                            view["changed"],
                            k,
                            view["targeted_losses"],
                            view["known_remaining"],
                            view["remainder"],
                            row["ranked_extra_found"],
                            row["ranked_remaining"],
                        ),
                        "SQL case counts differ",
                    )
                    require(
                        0 <= n <= size
                        and view["decision"] == "BLOCK"
                        and hit + missed > 0,
                        "Wrong full gate",
                    )
                    limit = row["limit"]
                    require(
                        20 * zero_probability(size, limit + 1, n) <= 1
                        and (
                            not n or 20 * zero_probability(size, limit + 1, n - 1) > 1
                        ),
                        "Nonminimal audit",
                    )
                    for sample, b in (
                        (40, view["if_40_clean"]),
                        (n, row["if_clean"]),
                        (n - 1, row["fewer"]),
                    ):
                        require(
                            0 <= b <= size - sample
                            and 20 * zero_probability(size, b, sample) > 1
                            and 20 * zero_probability(size, b + 1, sample) <= 1,
                            "Incorrect unseen bound",
                        )
                    require(
                        round(float(zero_probability(size, missed, n)), 10)
                        == row["random_miss_all"]
                        and round(float(Fraction(missed * n, size)), 6)
                        == row["random_expected_found"],
                        "Incorrect random comparison",
                    )
                    checked += 1
    require(checked == 24, "Incomplete audit")
    return checked


def snapshot(study):
    result = produce(study)
    require(
        canonical(result) == canonical(json.loads(EVIDENCE.read_text())),
        "Audit evidence changed",
    )
    audit(result)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--rebuild",
        action="store_true",
        help="Write the audited reconstruction in build/",
    )
    args = parser.parse_args()
    study = verified()
    if args.rebuild:
        result = produce(study)
        audit(result)
        dest = ROOT / "build" / EVIDENCE.name
        dest.parent.mkdir(exist_ok=True)
        dest.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n")
    else:
        result = snapshot(study)
    print("PASS · 24 fixed plans matched SQL and independent probability calculations")
    for name, runs in result["results"].items():
        for mode, row in runs.items():
            primary = next(
                r for r in row["plans"] if r["limit"] == policy()["primary_limit"]
            )
            print(
                name,
                mode,
                row["targeted"],
                row["targeted_losses"],
                row["known_remaining"],
                primary["draws"],
                primary["ranked_extra_found"],
                primary["random_expected_found"],
                primary["random_miss_all"],
                row["decision"],
            )


if __name__ == "__main__":
    main()
