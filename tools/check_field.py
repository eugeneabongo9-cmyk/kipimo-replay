"""Compare raw model trials to the frozen run, re-audit labels, then inject errors in memory."""

import json

from research.assets import OUT, sha
from research.field_audit import audit, check, qa_sql, transit_audit
from research.field_qa import data
from research.field_report import verified


def rejects(function, expected):
    try:
        function()
    except ValueError as exc:
        if expected in str(exc):
            print("Rejected", expected)
            return
        raise
    raise RuntimeError("Corruption undetected")


def main():
    ref = verified()
    audit()
    local = json.loads((OUT / "field.json").read_text())
    for k in ("qa", "transit", "summary"):
        check(local[k] == ref[k], f"Reproduction diverged in {k}")
    for k in ("field-qa-events", "field-transit-events", "field-repeat"):
        check(sha(OUT / (k + ".json")) == ref["raw"][k], f"Event digest drift in {k}")
    print("Published predictions reproduced. Variable load timings excluded.")
    qa = json.loads((OUT / "field-qa-events.json").read_text())
    for lang, source in data():
        cases = [e for e in qa if e["language"] == lang]
        check(
            qa_sql(source, list(reversed(cases))) == ref["qa"][lang],
            "Input order changed scores",
        )
        cases[0]["success"][0] ^= 1
        rejects(lambda: qa_sql(source, cases), "QA score drift")
        rejects(lambda: qa_sql(source, cases[:-1]), "QA key mismatch")
    departures = json.loads((OUT / "field-transit-events.json").read_text())
    departures[0] = departures[1]
    rejects(
        lambda: transit_audit(departures, local["load"]),
        "Missing or duplicate departure",
    )
    print("PASS · replay, external labels, event provenance and negative controls")


if __name__ == "__main__":
    main()
