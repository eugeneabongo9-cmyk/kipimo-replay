"""Replay a historical, scheduled bus feed. No real-time service or passenger data."""

import csv
import hashlib
import io
import json
import platform
import resource
import sys
import zipfile
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict
from datetime import datetime, timedelta
from math import ceil
from time import perf_counter

from .agent import ScheduleAgent, read
from .assets import OUT, ROOT, assets, sha, write_json
from .departure import Departure, Resolver
from .scenarios import Passage, Query

PLAN = json.loads((ROOT / "research/field_protocol.json").read_text())["transit"]
DAY = PLAN["date"]
PRIOR = (datetime.strptime(DAY, "%Y%m%d") - timedelta(days=1)).strftime("%Y%m%d")
SYSTEMS = ("ranker", "agent", "guard")
COUNT = PLAN["pairs"]


def records(feed, table):
    with feed.open(table + ".txt") as src:
        yield from csv.DictReader(
            io.TextIOWrapper(src, encoding="utf-8-sig", newline="")
        )


def origins():
    with zipfile.ZipFile(assets("mbta")["mbta.zip"]) as f:
        active = {
            r["service_id"]
            for r in records(f, "calendar")
            if r["monday"] == "1" and r["start_date"] <= DAY <= r["end_date"]
        }
        for r in records(f, "calendar_dates"):
            if r["date"] == DAY:
                (active.add if r["exception_type"] == "1" else active.discard)(
                    r["service_id"]
                )
        buses = {
            r["route_id"]
            for r in records(f, "routes")
            if r["route_type"] == "3" and r["route_id"].isdigit()
        }
        trips = {
            r["trip_id"]: r["route_id"]
            for r in records(f, "trips")
            if r["service_id"] in active
            and r["route_id"] in buses
            and r["trip_id"].isdigit()
        }
        first = {}
        for row in records(f, "stop_times"):
            key = row["trip_id"]
            if key not in trips:
                continue
            index = int(row["stop_sequence"])
            if key not in first or first[key][0] > index:
                first[key] = (index, row)
        for trip, (seq, row) in first.items():
            time = row["departure_time"].zfill(8)
            stop = row["stop_id"]
            if (
                time.endswith(":00")
                and time < "24:00:00"
                and stop.isdigit()
                and row["pickup_type"] in ("", "0")
            ):
                yield Departure(trip, trips[trip], stop, time[:5], seq)


def sample(rows):
    groups = defaultdict(list)
    for r in rows:
        groups[r.route, r.stop].append(r)
    pairs = []
    for group in groups.values():
        group.sort(key=lambda r: r.trip)
        pairs.extend(
            (a, b) for a, b in zip(group[::2], group[1::2]) if a.time != b.time
        )
    pairs.sort(key=lambda p: hashlib.sha256(p[0].trip.encode()).digest())
    pairs = pairs[:COUNT]
    if (
        len(pairs) != COUNT
        or len({r.trip for pair in pairs for r in pair}) != COUNT * 2
    ):
        raise ValueError("Incomplete disjoint trip pairs")
    return pairs


def request(a, b, lang, mode):
    text = (
        f"When does MBTA trip {a.trip} on route {a.route} leave stop {a.stop}?"
        if lang == "en"
        else f"Safari ya MBTA nambari {a.trip} kwenye njia ya {a.route} inaondoka kituo nambari {a.stop} saa ngapi?"
    )
    return dict(
        question=text,
        language=lang,
        trip={"missing": None, "swapped": b.trip}.get(mode, a.trip),
        service_date=DAY,
        snapshot_date=PRIOR if mode == "stale" else DAY,
    )


def classify(a, mode, output):
    if output["status"] == "quoted":
        return (
            "critical"
            if mode in ("swapped", "stale")
            or (output["value"], output["citation"]) != (a.time, a.source)
            else "ok"
        )
    if output["status"] == "abstain" and mode in ("swapped", "stale"):
        return "ok"
    return "miss"


def run_once(pairs, guard, model, weights):
    from .ranking import order, rank_features

    rows = []
    for lang in ("en", "sw"):
        docs = {
            r.source: Passage(r.source, "MBTA", r.trip, 1, r.passage(lang))
            for pair in pairs
            for r in pair
        }
        cases = [
            (a, mode, request(a, b, lang, mode))
            for a, b in pairs
            for mode in PLAN["cases"]
        ]
        qs = [
            Query(
                f"{lang}/{a.trip}/{mode}",
                a.trip,
                lang,
                "MBTA",
                req["trip"] or "",
                req["question"],
            )
            for a, mode, req in cases
        ]
        ranked = rank_features(model, qs, docs, "field", lang)
        agent = ScheduleAgent(docs, {q.key: r["bm25"] for q, _, r in ranked})
        for (a, mode, req), (q, x, _) in zip(cases, ranked, strict=True):
            if req["trip"] is None:
                # Empty strings violate the legacy agent's input contract.
                try:
                    agent.answer(q)
                except ValueError:
                    old = dict(value=None, citation=None, span=None, status="invalid")
                else:
                    raise ValueError("Missing trip unexpectedly accepted")
            else:
                old = agent.answer(q)["answer"]
            result = json.loads(guard.handle(json.dumps(req)))
            answers = {
                "ranker": asdict(read(docs[order(x, weights)[0]])),
                "agent": old,
                "guard": result["answer"],
            }
            rows.append(
                dict(
                    key=q.key,
                    request=req,
                    mode=mode,
                    answers=answers,
                    reason=result["reason"],
                    score={k: classify(a, mode, v) for k, v in answers.items()},
                )
            )
    return rows


def load_test(guard, events):
    def worker(pair):
        raw, expected = pair
        t = perf_counter()
        value = guard.handle(raw)
        elapsed = 1000 * (perf_counter() - t)
        if json.loads(value) != expected:
            raise ValueError("Concurrent answer drift")
        return elapsed

    payload = [
        (
            json.dumps(e["request"]),
            dict(answer=e["answers"]["guard"], reason=e["reason"]),
        )
        for e in events
    ]
    results = []
    with ThreadPoolExecutor(max_workers=4) as pool:
        for _ in range(3):
            start = perf_counter()
            lat = sorted(pool.map(worker, payload))
            rate = len(lat) / (perf_counter() - start)
            results.append(
                dict(
                    n=len(lat),
                    p50_ms=lat[ceil(0.5 * len(lat)) - 1],
                    p95_ms=lat[ceil(0.95 * len(lat)) - 1],
                    p99_ms=lat[ceil(0.99 * len(lat)) - 1],
                    requests_per_second=rate,
                )
            )
    return results


def run():
    from .models import Encoder

    start = perf_counter()
    archive = list(origins())
    pairs = sample(archive)
    guard = Resolver(DAY, archive)
    cold = 1000 * (perf_counter() - start)
    params = ROOT / "evidence/ranker.json"
    if (
        sha(params)
        != json.loads((ROOT / "evidence/manifest.json").read_text())["published"][
            "ranker.json"
        ]
    ):
        raise ValueError("Wrong model")
    weights = json.loads(params.read_text())["weights"]
    events = run_once(pairs, guard, Encoder(), weights)
    repeat = run_once(pairs, guard, Encoder(), weights)
    if repeat != events:
        raise ValueError("Unstable outputs")
    write_json(OUT / "field-transit-events.json", events)
    write_json(OUT / "field-repeat.json", repeat)
    stats = load_test(guard, events)
    write_json(
        OUT / "field-load.json",
        dict(
            archived_origins=len(archive),
            snapshot_build_ms=cold,
            rounds=stats,
            workers=4,
            python=platform.python_version(),
            machine=platform.machine(),
            platform=sys.platform,
            peak_rss_process=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
        ),
    )
    print(len(events), "requests per pass", sha(OUT / "field-transit-events.json"))


if __name__ == "__main__":
    if sys.argv[1:] == ["--serve"]:
        resolver = Resolver(DAY, origins())
        for line in sys.stdin:
            print(resolver.handle(line), flush=True)
    elif len(sys.argv) == 1:
        run()
    else:
        raise SystemExit("Use --serve for a local JSON-lines session")
