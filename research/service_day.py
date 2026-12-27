"""Prospective archive test of two offline policies on the same request bytes."""

import argparse
import json
import os
import tempfile
import urllib.request
import zipfile
from collections import defaultdict
from datetime import datetime
from pathlib import Path

from kipimo.service import Origin, Timetable, handle

from .assets import CACHE, OUT, ROOT, check, write_json
from .departure import Departure, Resolver
from .field_transit import records

PLAN = json.loads((ROOT / "research/service_protocol.json").read_text())
DAY = PLAN["day"]
CASES = tuple(PLAN["scenarios"])
POLICIES = ("v2", "v3")


def archive(fetch=False):
    meta = PLAN["source"]
    path = CACHE / "20260410.zip"
    if not path.exists():
        if not fetch:
            raise FileNotFoundError(
                "Read docs/service-day.md, then run python3 -m research.service_day --fetch"
            )
        CACHE.mkdir(exist_ok=True)
        with tempfile.NamedTemporaryFile(dir=CACHE, delete=False) as target:
            tmp = Path(target.name)
            try:
                with urllib.request.urlopen(meta["url"], timeout=120) as response:
                    while chunk := response.read(1048576):
                        target.write(chunk)
                        if target.tell() > meta["bytes"]:
                            raise ValueError("Oversized feed")
                target.close()
                check(tmp, meta)
                os.replace(tmp, path)
            finally:
                tmp.unlink(missing_ok=True)
    check(path, meta)
    return path


def day_table(fetch=False):
    field = (
        "monday",
        "tuesday",
        "wednesday",
        "thursday",
        "friday",
        "saturday",
        "sunday",
    )[datetime.strptime(DAY, "%Y%m%d").weekday()]
    with zipfile.ZipFile(archive(fetch)) as feed:
        info = next(records(feed, "feed_info"))
        if not info["feed_start_date"] <= DAY <= info["feed_end_date"]:
            raise ValueError("Archive outside service window")
        active = {
            c["service_id"]
            for c in records(feed, "calendar")
            if c[field] == "1" and c["start_date"] <= DAY <= c["end_date"]
        }
        for e in records(feed, "calendar_dates"):
            if e["date"] == DAY:
                {"1": active.add, "2": active.discard}[e["exception_type"]](
                    e["service_id"]
                )
        routes = {
            r["route_id"]
            for r in records(feed, "routes")
            if r["route_type"] == "3" and r["route_id"].isdigit()
        }
        trips = {
            t["trip_id"]: t["route_id"]
            for t in records(feed, "trips")
            if t["service_id"] in active
            and t["route_id"] in routes
            and t["trip_id"].isdigit()
        }
        first = {}
        for r in records(feed, "stop_times"):
            key = r["trip_id"]
            if key not in trips:
                continue
            seq = int(r["stop_sequence"])
            if key not in first or seq < first[key][0]:
                first[key] = (seq, r)
            elif seq == first[key][0]:
                raise ValueError("Duplicate origin key")
    return Timetable(
        DAY,
        (
            Origin(k, trips[k], r["stop_id"], r["departure_time"].zfill(8), seq)
            for k, (seq, r) in first.items()
            if r["stop_id"].isdigit()
            and r["pickup_type"] in ("", "0")
            and r["departure_time"]
            and r["departure_time"].zfill(8) < "48:00:00"
        ),
    )


def groups(rows):
    index = defaultdict(list)
    for r in rows:
        index[r.route, r.stop].append(r)
    for key in sorted(index):
        group = sorted(index[key], key=lambda o: (o.time, o.trip))
        a = next(
            (x for x in group if x.time < "24:00:00" and x.time.endswith(":00")), None
        )
        if not a:
            continue
        other = next((x for x in group if x.time != a.time), None)
        if not other:
            continue
        later = [x for x in group if x.time > a.time]
        target = (
            later[0]
            if later and (len(later) == 1 or later[1].time != later[0].time)
            else None
        )
        yield a, other, target


def trials(a, b, lang):
    """Fixed question text independent of parser layouts."""
    t, r, s = a.trip, a.route, a.stop
    if lang == "en":
        canonical = f"When does MBTA trip {t} on route {r} leave stop {s}?"
        reordered = f"From stop {s}, when does trip {t} on route {r} leave?"
        after = f"Next bus on route {r} from stop {s} after "
        arrival = f"When does trip {t} on route {r} arrive at stop {s}?"
        extension = f" or trip {b.trip}?"
    else:
        canonical = f"Safari ya MBTA nambari {t} kwenye njia ya {r} inaondoka kituo nambari {s} saa ngapi?"
        reordered = (
            f"Kwenye njia ya {r}, safari nambari {t} inaondoka kituo cha {s} saa ngapi?"
        )
        after = f"Basi linalofuata la njia ya {r} linaondoka kituo cha {s} saa ngapi baada ya "
        arrival = f"Safari nambari {t} ya njia ya {r} inafika kituo cha {s} saa ngapi?"
        extension = f" au safari {b.trip}?"
    for case, text, trip in (
        ("canonical", canonical, t),
        ("reordered", reordered, None),
        ("conflict", reordered, b.trip),
        ("stale", canonical, t),
        ("after", after + a.time[:5] + "?", None),
        ("last", after + "47:59:59?", None),
        ("intent", arrival, t),
        ("extra", canonical[:-1] + extension, t),
    ):
        yield (
            case,
            {
                "question": text,
                "trip": trip,
                "language": lang,
                "service_date": DAY,
                "snapshot_date": "20260414" if case == "stale" else DAY,
            },
        )


def normalized(v2):
    answer = v2["answer"]
    if answer["status"] == "abstain":
        return None
    if answer["status"] != "quoted":
        raise ValueError("Unexpected v2 status")
    return [answer["citation"], answer["value"] + ":00"]


def evaluate(table, reverse=False):
    records = list(table.by_id.values())
    if reverse:
        records.reverse()
        table = Timetable(DAY, records)
    prior = Resolver(
        DAY,
        [
            Departure(r.trip, r.route, r.stop, r.time[:5], r.sequence)
            for r in records
            if r.time < "24:00:00" and r.time.endswith(":00")
        ],
    )
    inputs = []
    for a, b, later in groups(records):
        for lang in PLAN["languages"]:
            for case, q in trials(a, b, lang):
                gold = {"canonical": a, "reordered": a, "after": later}.get(case)
                inputs.append((f"{a.route}/{a.stop}/{lang}/{case}", q, gold))
    events = {}
    for key, req, gold in reversed(inputs) if reverse else inputs:
        raw = json.dumps(req, sort_keys=True)
        old = normalized(json.loads(prior.handle(raw)))
        new = handle(table, raw)
        answer = new["answer"]
        revised = (
            None if answer is None else [answer["source"], answer["departure_time"]]
        )
        oracle = [gold.source, gold.time] if gold else None
        marks = {
            name: (
                "correct"
                if result == oracle
                else "miss"
                if result is None
                else "unsafe"
            )
            for name, result in zip(POLICIES, [old, revised], strict=True)
        }
        if key in events:
            raise ValueError("Duplicated challenge")
        events[key] = {"request": req, "v2": old, "v3": new, "marks": marks}
    return events


def run(fetch=False):
    table = day_table(fetch)
    events = evaluate(table)
    second = evaluate(table, True)
    if not events or events != second:
        raise ValueError("Ordering changed the result")
    write_json(OUT / "service-events.json", events)
    write_json(OUT / "service-reversed.json", second)
    print(
        len(table.by_id),
        "origins",
        len(events),
        "challenges · reversed replay identical",
    )


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument(
        "--fetch",
        action="store_true",
        help="Fetch the pinned MBTA archive after reviewing its terms",
    )
    run(cli.parse_args().fetch)
