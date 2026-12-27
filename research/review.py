"""Prepare fresh prompts and blinded language review. No model or automatic approval."""

import argparse
import csv
import hashlib
import json
import re
from collections import Counter
from pathlib import Path

from .assets import OUT, write_json
from .field_transit import DAY, origins, sample

FOLDER = OUT / "review"
HEADER = ("case", "date", "route", "trip", "stop", "departure", "english", "kiswahili")
VOTES = ("equivalent", "different", "ambiguous", "unnatural")
BALLOT = (*HEADER, "packet", "label")


def require(condition, message):
    if not condition:
        raise ValueError(message)


def safe(value):
    return (
        isinstance(value, str)
        and 0 < len(value) <= 400
        and value == value.strip()
        and value[0] not in "=+-@"
        and value.isprintable()
    )


def read_csv(path, header):
    with path.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.reader(stream, strict=True)
        require(tuple(next(reader, ())) == header, "Unexpected review columns")
        data = list(reader)
    require(
        data and all(len(r) == len(header) and all(safe(v) for v in r) for r in data),
        "Blank, malformed or unsafe entry",
    )
    require(len({r[0] for r in data}) == len(data), "Duplicate review key")
    return {r[0]: tuple(r) for r in data}


def write_csv(path, header, rows):
    with path.open("x", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(header)
        writer.writerows(rows)


def fingerprint(rows):
    return hashlib.sha256(
        json.dumps(sorted(rows.values()), ensure_ascii=True).encode()
    ).hexdigest()


def reserve(records, n=240):
    used = {r.trip for pair in sample(records) for r in pair}
    # One unused trip per route and stop pair. Reusing an agency does not ensure independence.
    holdout = {}
    for row in sorted(
        records, key=lambda x: hashlib.sha256(("reserve/" + x.trip).encode()).digest()
    ):
        if row.trip not in used:
            holdout.setdefault((row.route, row.stop), row)
    require(len(holdout) >= n, "Too few untouched origins")
    return {
        f"Q{i + 1:03}": (f"Q{i + 1:03}", DAY, r.route, r.trip, r.stop, r.time)
        for i, r in enumerate(list(holdout.values())[:n])
    }


def validate_prompts(expected, rows):
    require(rows.keys() == expected.keys(), "Missing or extra prompt")
    for key, row in rows.items():
        require(
            row[:6] == expected[key] and row[6].casefold() != row[7].casefold(),
            "Changed source or copied translation",
        )
        require(
            all(row[5] not in text for text in row[6:]), "Question exposes departure"
        )
    for j in (6, 7):
        require(
            len({r[j].casefold() for r in rows.values()}) == len(rows),
            "Duplicate question",
        )


def make_ballot(directory, slot, rows, keys):
    packet = fingerprint(rows)
    order = sorted(keys, key=lambda k: hashlib.sha256((slot + k).encode()).digest())
    path = directory / (slot + ".csv")
    write_csv(path, BALLOT, [(*rows[k], packet, "") for k in order])


def accept(rows, ballot, keys):
    packet = fingerprint(rows)
    require(set(ballot) == set(keys), "Incomplete or extra vote")
    result = {}
    for key, row in ballot.items():
        require(row[:-1] == (*rows[key], packet), "Changed or stale review packet")
        require(row[-1] in VOTES, "Unknown review label")
        result[key] = row[-1]
    return result


def compare(left, right):
    require(left and left.keys() == right.keys(), "Unpaired review")
    conflict = sorted(k for k in left if left[k] != right[k])
    n = len(left)
    chance = sum(
        Counter(left.values())[k] * Counter(right.values())[k] for k in VOTES
    ) / (n * n)
    observed = (n - len(conflict)) / n
    return dict(
        agreement=observed,
        cohen_kappa=(observed - chance) / (1 - chance) if chance != 1 else None,
        conflicts=conflict,
    )


def assess(rows, submissions):
    require(
        2 <= len(submissions) <= 3, "Two reviewers and an optional adjudicator expected"
    )
    codes = [code for code, _ in submissions]
    require(
        len(set(codes)) == len(codes)
        and all(re.fullmatch("[a-z][a-z0-9_-]{2,31}", code) for code in codes),
        "Distinct lower-case reviewer codes required",
    )
    a, b = (accept(rows, v, rows) for _, v in submissions[:2])
    report = compare(a, b)
    pending = report["conflicts"]
    final = {k: v for k, v in a.items() if k not in pending}
    if len(submissions) == 3:
        require(pending, "No disputed votes")
        final.update(accept(rows, submissions[2][1], pending))
    return {
        **report,
        "packet": fingerprint(rows),
        "ballots": [fingerprint(v) for _, v in submissions],
        "unresolved": len(rows) - len(final),
        "labels": final,
        "revise": sorted(k for k, v in final.items() if v != "equivalent"),
        "scope": "Language quality only. Reviewer identities require independent verification.",
        "production_approval": False,
    }


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("step", choices=["reserve", "blind", "compare"])
    cli.add_argument("votes", nargs="*", metavar="code=path")
    args = cli.parse_args()
    FOLDER.mkdir(parents=True, exist_ok=True)
    source = reserve(list(origins()))
    author = FOLDER / "author.csv"
    if args.step == "reserve":
        write_csv(author, HEADER, [(*x, "", "") for x in source.values()])
        print("Reserved", len(source), "new trip IDs in", author)
        return
    prompts = read_csv(author, HEADER)
    validate_prompts(source, prompts)
    if args.step == "blind":
        for slot in ("first", "second"):
            make_ballot(FOLDER, slot, prompts, prompts)
        print("Two independent ballot files prepared in", FOLDER)
        return
    submissions = []
    for pair in args.votes:
        code, name = pair.split("=", 1)
        submissions.append((code, read_csv(Path(name), BALLOT)))
    result = assess(prompts, submissions)
    write_json(FOLDER / "language-review.json", result)
    if result["unresolved"]:
        make_ballot(FOLDER, "adjudicate", prompts, result["conflicts"])
    print(
        "Disagreements",
        len(result["conflicts"]),
        "Unresolved",
        result["unresolved"],
        "Revise",
        len(result["revise"]),
    )
    if result["unresolved"] or result["revise"]:
        raise SystemExit(4)


if __name__ == "__main__":
    try:
        main()
    except (ValueError, csv.Error, OSError) as err:
        print("INVALID", err)
        raise SystemExit(3)
