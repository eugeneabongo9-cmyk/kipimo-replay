"""Rebuild an exported review from the audited study. Filters cannot change the verdict."""

import argparse
import json
import sqlite3
from pathlib import Path

from kipimo.audit import unique

from .afriqa import ARMS, CELLS, ENGINES, decision, require, verified

NAMES = {
    "00": "Kiswahili only",
    "10": "Search only",
    "01": "Reader only",
    "11": "Both stages",
}
OUTCOMES = {
    "Y": "Correct answer",
    "S": "Wrong span",
    "D": "Wrong source",
    "N": "No passage",
    "?": "Reference absent",
}
TRANSITIONS = {
    (True, True): "kept",
    (True, False): "loss",
    (False, True): "gain",
    (False, False): "miss",
}


def expected_review(study, engine, arm, scope, cell, focus):
    require(
        engine in ENGINES
        and arm in ARMS
        and cell in CELLS
        and scope in ("all", "extractable")
        and focus in ("loss", "gain", "miss", "kept", "all"),
        "Unknown review selection",
    )
    block = study["summary"][scope][engine][arm]
    status = (
        "Control"
        if cell == "00"
        else "Reference"
        if arm == "human"
        else decision(block["cells"], cell).title()
    )
    selected = []
    for row in study["rows"]:
        if scope == "extractable" and row["label"] == "absent":
            continue
        signals = {k: row[engine][j] for k, j in zip(CELLS, ARMS[arm], strict=True)}
        transition = TRANSITIONS[signals["00"] == "Y", signals[cell] == "Y"]
        if focus in ("all", transition):
            selected.append(
                {
                    "id": row["id"],
                    "family": row["group"],
                    "reference": row["label"],
                    "change": transition,
                    "results": {k: OUTCOMES[x] for k, x in signals.items()},
                }
            )
    return {
        "schema": "kipimo.afriqa.review.v1",
        "events_sha256": study["events_sha256"],
        "engine": engine,
        "wording": arm,
        "scope": scope,
        "cell": cell,
        "change": NAMES[cell],
        "comparison": status,
        "production": "HOLD",
        "cohort": block,
        "filter": focus,
        "selected_cases": selected,
    }


def confirm(study, review):
    engine, arm, scope, cell, focus = (
        review[k] for k in ("engine", "wording", "scope", "cell", "filter")
    )
    expected = expected_review(study, engine, arm, scope, cell, focus)
    # Canonical JSON also distinguishes a Boolean from zero or one.
    require(
        json.dumps(review, sort_keys=True, allow_nan=False)
        == json.dumps(expected, sort_keys=True, allow_nan=False),
        "Review differs from recorded evidence",
    )
    total = expected["cohort"]["cells"][cell]["losses"]
    return ("BLOCK" if expected["comparison"] == "Block" else "HOLD"), total


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("review", type=Path)
    args = cli.parse_args()
    try:
        with args.review.open("rb") as stream:
            raw = stream.read(512 * 1024 + 1)
        require(len(raw) <= 512 * 1024, "Oversized review")
        review = json.loads(raw, object_pairs_hook=unique)
        status, losses = confirm(verified(), review)
        print(
            "Verified",
            review["engine"],
            review["wording"],
            review["cell"],
            review["scope"],
            "·",
            len(review["selected_cases"]),
            "shown ·",
            losses,
            "cohort losses ·",
            status,
        )
        return 2 if status == "BLOCK" else 4
    except (
        ValueError,
        KeyError,
        TypeError,
        RecursionError,
        OSError,
        IndexError,
        sqlite3.Error,
    ):
        print("INVALID · review or local study could not be verified")
        return 3


if __name__ == "__main__":
    raise SystemExit(main())
