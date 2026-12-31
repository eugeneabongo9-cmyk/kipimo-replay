"""Rank changed responses without labels and verify retrospective review queues."""

import argparse
import json
import math
import re
import sqlite3
from contextlib import closing
from pathlib import Path

from kipimo.audit import unique

from .afriqa_run import require
from .assets import ROOT, sha

PLAN = ROOT / "research/priority_protocol.json"
LOCK = "279063ad671514b2402421fda8493af3ed17d1ecf6c4b4b4ab18aadd6fa20110"
SNAPSHOT = ROOT / "evidence/priority.json"
MANIFEST = ROOT / "evidence/priority-manifest.json"
MODES = ("drop", "old", "new")
SIGNALS = ("id", "old", "new", "change")
KINDS = ("same", "answer", "source", "both")


def protocol():
    require(sha(PLAN) == LOCK, "Review protocol changed")
    return json.loads(PLAN.read_text())


def kind(a, b):
    """Only a change in the designated response text or source can flip the score."""
    return KINDS[2 * (a[0] != b[0]) + (a[1].strip() != b[1].strip())]


def order(signals, mode):
    """Public label-free boundary. Smaller keys get reviewed first."""
    require(mode in MODES, "Unknown order")
    keys = []
    seen = set()
    for row in signals:
        require(
            type(row) is dict and row.keys() == set(SIGNALS),
            "Expected only id, old, new and change",
        )
        require(
            all(
                type(row[k]) is int and 0 <= row[k] <= 2**52 - 1
                for k in ("id", "old", "new")
            ),
            "Bad ID or margin",
        )
        i, old, new = row["id"], row["old"], row["new"]
        require(
            i not in seen and row["change"] in KINDS, "Duplicate ID or unknown change"
        )
        seen.add(i)
        if row["change"] != "same":
            keys.append(({"drop": new - old, "old": -old, "new": new}[mode], i))
    return [i for _, i in sorted(keys)]


def chance(n, losses, budget):
    """Exact equal-tail quantiles for random sampling from the changed set."""
    require(0 <= budget <= n and 0 <= losses <= n, "Invalid sampling frame")
    total = math.comb(n, budget)
    cumulative = 0
    low = None
    for count in range(max(0, budget - n + losses), min(budget, losses) + 1):
        cumulative += math.comb(losses, count) * math.comb(n - losses, budget - count)
        if low is None and 40 * cumulative >= total:
            low = count
        if 40 * cumulative >= 39 * total:
            return {
                "mean": round(budget * losses / n, 6) if n else 0,
                "range": [low, count],
            }
    raise ValueError("Empty sampling frame")


def canonical(data):
    return json.dumps(data, allow_nan=False, sort_keys=True, separators=(",", ":"))


def summarize(rows):
    signals = [{k: r[k] for k in SIGNALS} for r in rows]
    rankings = {k: order(signals, k) for k in MODES}
    losses = {r["id"] for r in rows if r["result"][0] == "Y" and r["result"][1] != "Y"}
    gains = sum(r["result"][0] != "Y" and r["result"][1] == "Y" for r in rows)
    n = len(rankings["drop"])
    results = {
        "cases": len(rows),
        "changed": n,
        "losses": len(losses),
        "gains": gains,
        "correct": [sum(r["result"][j] == "Y" for r in rows) for j in [0, 1]],
        "sources": [sum(r["result"][j] != "D" for r in rows) for j in [0, 1]],
        "decision": "BLOCK" if losses else "HOLD",
        "last_loss": {},
        "budgets": {},
    }
    for k, ids in rankings.items():
        positions = [pos for pos, i in enumerate(ids, 1) if i in losses]
        require(len(positions) == len(losses), "Lost response omitted")
        results["last_loss"][k] = max(positions, default=None)
    for pct in protocol()["budget_percent"]:
        budget = (pct * n + 99) // 100
        s = {"review": budget, "random": chance(n, len(losses), budget)}
        for k, ids in rankings.items():
            found = len(losses.intersection(ids[:budget]))
            s[k] = {
                "found": found,
                "missed": len(losses) - found,
                "precision": round(found / budget, 6) if budget else None,
                "recall": round(found / len(losses), 6) if losses else None,
            }
        results["budgets"][str(pct)] = s
    return results, rankings


def check_rows(rows, name, previous):
    n = protocol()["cohorts"][name]["n"]
    require(type(rows) is list and len(rows) == n, "Missing cases")
    for i, r in enumerate(rows):
        require(
            type(r) is dict
            and set(r) == set(SIGNALS) | {"result"}
            and type(r["id"]) is int
            and i == r["id"],
            "Unexpected case or order",
        )
        code = r["result"]
        require(type(code) is str and re.fullmatch("[YSD?]{2}", code), "Missing arm")
        a, b = code
        if name == "reader":
            old = previous[i]
            require(
                code == old["cells"][:2] and r["change"] in ("answer", "same"),
                "Reader comparison changed",
            )
        else:
            require("?" not in code and r["change"] != "answer", "Invalid search pair")
        if r["change"] == "same":
            require(a == b, "Unchanged response cannot flip")
            if name == "search":
                require(r["old"] == r["new"], "Identical reader input changed")
        elif r["change"] in ("source", "both"):
            require("D" in code, "Two different designated passages")
    return summarize(rows)


def reconcile(rows, summary, orders):
    """Independently rank all three queues and count losses cumulatively in SQLite."""
    with closing(sqlite3.connect(":memory:")) as db:
        db.execute(
            "CREATE TABLE pairs(i INTEGER PRIMARY KEY, a INTEGER,b INTEGER,kind TEXT,x TEXT,y TEXT)"
        )
        db.executemany(
            "INSERT INTO pairs VALUES(?,?,?,?,?,?)",
            [(r["id"], r["old"], r["new"], r["change"], *r["result"]) for r in rows],
        )
        db.execute("PRAGMA query_only=ON")
        actual = db.execute("""SELECT count(*),sum(kind!='same'),sum(x='Y'),sum(y='Y'),sum(x!='D'),sum(y!='D'),
          sum(x!='Y' AND y='Y'),sum(x='Y' AND y!='Y') FROM pairs""").fetchone()
        require(
            actual
            == (
                summary["cases"],
                summary["changed"],
                *summary["correct"],
                *summary["sources"],
                summary["gains"],
                summary["losses"],
            ),
            "SQL counts differ",
        )
        for k, expr in (("drop", "a-b DESC"), ("old", "a DESC"), ("new", "b ASC")):
            # Only fixed in-module expressions are interpolated.
            sql = f"""SELECT i, sum(x='Y' AND y!='Y') OVER (ORDER BY {expr},i) FROM pairs
                 WHERE kind!='same' ORDER BY {expr},i"""
            ranked = db.execute(sql).fetchall()
            require(orders[k] == [row[0] for row in ranked], "SQL queue differs")
            require(
                summary["last_loss"][k]
                == next(
                    (j for j, (_, v) in enumerate(ranked, 1) if v and v == actual[-1]),
                    None,
                ),
                "Last loss differs",
            )
            for pct, values in summary["budgets"].items():
                count = math.ceil(len(ranked) * int(pct) / 100)
                require(
                    count == values["review"]
                    and (ranked[count - 1][1] if count else 0) == values[k]["found"],
                    "SQL capture differs",
                )


def locked():
    return json.loads((ROOT / "research/priority_lock.json").read_text())


def inspect(data, reader):
    plan = protocol()
    require(
        set(data)
        == {"version", "predictions_sha256", "queues_sha256", "cohorts", "production"}
        and data["version"] == plan["version"]
        and data["production"] == "HOLD",
        "Wrong study version or release",
    )
    require(data["cohorts"].keys() == plan["cohorts"].keys(), "Missing cohort")
    queues = {
        "version": plan["version"],
        "predictions_sha256": data["predictions_sha256"],
    }
    for key in ("predictions_sha256", "queues_sha256"):
        require(re.fullmatch("[a-f0-9]{64}", data[key]), "Invalid provenance")
    require(
        {
            "queues.json": data["queues_sha256"],
            "predictions.json": data["predictions_sha256"],
        }
        == locked(),
        "Changed pre-score digests",
    )
    for name, part in data["cohorts"].items():
        require(part.keys() == {"rows", "summary"}, "Unexpected fields")
        result, orders = check_rows(part["rows"], name, reader["rows"])
        require(
            canonical(part["summary"]) == canonical(result), "Priority summary changed"
        )
        reconcile(part["rows"], result, orders)
        queues[name] = orders
    import hashlib

    frozen = (json.dumps(queues, indent=2, sort_keys=True) + "\n").encode()
    require(
        hashlib.sha256(frozen).hexdigest() == data["queues_sha256"],
        "Ranking differs from blind queue",
    )


def manifest():
    names = [
        "research/priority" + suffix
        for suffix in (
            ".py",
            "_run.py",
            "_audit.py",
            ".sql",
            "_protocol.json",
            "_lock.json",
        )
    ]
    names += ["evidence/reader-repair-manifest.json", "evidence/priority.json"]
    return {name: sha(ROOT / name) for name in names}


def verified(reader=None):
    from .repair import verified as verify_reader

    require(
        manifest() == json.loads(MANIFEST.read_text()),
        "Priority source or evidence changed",
    )
    data = json.loads(SNAPSHOT.read_text(), object_pairs_hook=unique)
    inspect(data, reader if reader is not None else verify_reader())
    return data


def packet(study, cohort, mode, budget):
    """Give reviewers case IDs only. Keep the outcome and rank signals out of the file."""
    part = study["cohorts"][cohort]
    require(
        type(budget) is int and 0 <= budget <= part["summary"]["changed"],
        "Invalid budget",
    )
    ids = order([{k: r[k] for k in SIGNALS} for r in part["rows"]], mode)
    return {
        "schema": "kipimo.queue.v1",
        "queues_sha256": study["queues_sha256"],
        "cohort": cohort,
        "mode": mode,
        "budget": budget,
        "ids": ids[:budget],
    }


def confirm(study, file):
    expected = packet(study, file["cohort"], file["mode"], file["budget"])
    require(
        canonical(expected) == canonical(file), "Changed review order, IDs or digest"
    )
    return study["cohorts"][file["cohort"]]["summary"]


def load_file(path):
    with path.open("rb") as stream:
        data = stream.read(2_000_001)
    require(len(data) <= 2_000_000, "File exceeds 2 MB")
    return json.loads(data, object_pairs_hook=unique)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    options = cli.add_mutually_exclusive_group()
    options.add_argument(
        "--rank",
        type=Path,
        help="Rank an unlabelled JSON array of id, old, new and change records",
    )
    options.add_argument(
        "--review",
        type=Path,
        help="Verify IDs and order against the complete frozen study",
    )
    options.add_argument("--gate", choices=["search", "reader"])
    cli.add_argument("--mode", choices=MODES)
    args = cli.parse_args()
    if args.mode and not args.rank:
        cli.error("--mode requires --rank")
    try:
        if args.rank:
            rows = load_file(args.rank)
            require(type(rows) is list and rows, "Expected a nonempty list")
            print(json.dumps(order(rows, args.mode or "drop")))
            return 0
        study = verified()
        if args.review:
            request = load_file(args.review)
            result = confirm(study, request)
            print("Verified", len(request["ids"]), "queued IDs ·", end=" ")
        elif args.gate:
            result = study["cohorts"][args.gate]["summary"]
        else:
            print("PASS · both queues and all budgets agree with SQL")
            print(
                json.dumps(
                    {k: v["summary"] for k, v in study["cohorts"].items()}, indent=2
                )
            )
            return 0
        print(
            result["decision"],
            result["losses"],
            "losses in",
            result["cases"],
            "cases · live HOLD",
        )
        return 2 if result["losses"] else 4
    except (
        ValueError,
        TypeError,
        KeyError,
        IndexError,
        RecursionError,
        OSError,
        sqlite3.Error,
    ) as exc:
        print("INVALID", exc)
        return 3


if __name__ == "__main__":
    raise SystemExit(main())
