"""A bilingual, closed grammar for exact-trip and strictly later origin departures."""

import json
import re
import sys
from bisect import bisect_right
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from types import MappingProxyType

from research.departure import KEYS, unique

CONFIG = json.loads(Path(__file__).with_suffix(".json").read_text())
SLOTS = {
    "trip": r"#?([0-9]{1,16})",
    "stop": r"#?([0-9]{1,16})",
    "route": r"#?([0-9]{1,8})",
    "after": r"((?:[0-3][0-9]|4[0-7]):[0-5][0-9](?::[0-5][0-9])?)",
}


def seconds(value):
    if type(value) is not str or not re.fullmatch(SLOTS["after"], value):
        raise ValueError("Invalid service time")
    h, m, *s = map(int, value.split(":"))
    return 3600 * h + 60 * m + (s[0] if s else 0)


def compile_patterns(grammar):
    for lang, intents in grammar.items():
        for intent, layouts in intents.items():
            for layout in layouts:
                pieces = re.split(r"\{([a-z]+)\}", layout.lower())
                fields = pieces[1::2]
                if sorted(fields) != sorted(["route", "stop", intent]):
                    raise ValueError("Invalid grammar")
                pattern = "".join(
                    SLOTS[x] if i % 2 else re.escape(x) for i, x in enumerate(pieces)
                )
                yield lang, intent, fields, re.compile(pattern)


PATTERNS = tuple(compile_patterns(CONFIG["grammar"]))


def parse(lang, question):
    if (
        type(question) is not str
        or len(question) > 256
        or not re.fullmatch(r"[A-Za-z0-9 #,:?]+", question)
    ):
        return None
    line = re.sub(" +", " ", question.strip().lower()).removesuffix("?").rstrip()
    matches = []
    for language, intent, fields, pattern in PATTERNS:
        if lang == language and (matched := pattern.fullmatch(line)):
            matches.append((intent, dict(zip(fields, matched.groups(), strict=True))))
    return matches[0] if len(matches) == 1 else None


@dataclass(frozen=True)
class Origin:
    trip: str
    route: str
    stop: str
    time: str
    sequence: int

    def __post_init__(self):
        for name in ("trip", "route", "stop"):
            value = getattr(self, name)
            if (
                type(value) is not str
                or not re.fullmatch("[0-9]+", value)
                or not re.fullmatch(SLOTS[name], value)
            ):
                raise ValueError("Invalid numeric identifier")
        if type(self.sequence) is not int or not 0 <= self.sequence <= 2147483647:
            raise ValueError("Invalid stop sequence")
        seconds(self.time)
        if len(self.time) != 8:
            raise ValueError("Source must have second precision")

    @property
    def source(self):
        return f"{self.trip}/{self.sequence}/{self.stop}"


def refusal(reason):
    return {"status": "abstain", "reason": reason, "answer": None}


class Timetable:
    """One immutable service day, with sorted per-origin times and explicit tie checks."""

    def __init__(self, day, rows):
        if type(day) is not str or not re.fullmatch("[0-9]{8}", day):
            raise ValueError("Invalid day")
        date = datetime.strptime(day, "%Y%m%d")
        self.day = day
        self.date = date
        trips = {}
        schedules = {}
        for row in rows:
            if not isinstance(row, Origin) or row.trip in trips:
                raise ValueError("Invalid or duplicate trip")
            trips[row.trip] = row
            schedules.setdefault((row.route, row.stop), []).append(
                (seconds(row.time), row.trip)
            )
        if not trips:
            raise ValueError("Empty feed")
        self.by_id = MappingProxyType(trips)
        self.index = MappingProxyType(
            {k: tuple(sorted(v)) for k, v in schedules.items()}
        )

    def resolve(self, req):
        if (
            type(req) is not dict
            or set(req) != KEYS
            or any(type(req[k]) is not str for k in KEYS - {"trip"})
        ):
            return refusal("schema")
        raw = req["trip"]
        if raw is not None and (
            type(raw) is not str or not re.fullmatch("[0-9]{1,16}", raw)
        ):
            return refusal("schema")
        if req["service_date"] != self.day or req["snapshot_date"] != self.day:
            return refusal("date_mismatch")
        parsed = parse(req["language"], req["question"])
        if not parsed:
            return refusal("unsupported")
        kind, slots = parsed
        if raw is not None and slots.get("trip") != raw:
            return refusal("trip_conflict")
        key = (slots["route"], slots["stop"])
        if kind == "trip":
            origin = self.by_id.get(slots["trip"])
            if not origin or key != (origin.route, origin.stop):
                return refusal("no_exact_origin")
        else:
            times = self.index.get(key, ())
            i = bisect_right(times, seconds(slots["after"]), key=lambda t: t[0])
            if i == len(times):
                return refusal("no_later_service" if times else "no_exact_origin")
            when, trip = times[i]
            if i + 1 < len(times) and times[i + 1][0] == when:
                return refusal("ambiguous")
            origin = self.by_id[trip]
        return {
            "status": "quoted",
            "reason": kind,
            "answer": {
                "source": origin.source,
                "service_date": self.day,
                "departure_time": origin.time,
                "offset_days": seconds(origin.time) // 86400,
                "route": origin.route,
            },
        }


def handle(schedule, line):
    try:
        if len(line) > 2048:
            return refusal("schema")
        return schedule.resolve(json.loads(line, object_pairs_hook=unique))
    except (UnicodeError, ValueError, TypeError, RecursionError):
        return refusal("schema")


def demo():
    return Timetable(CONFIG["day"], [Origin(**r) for r in CONFIG["demo"]])


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--archive",
        action="store_true",
        help="Use the verified historical MBTA snapshot instead of the fictional demo",
    )
    if parser.parse_args().archive:
        from research.service_day import day_table

        schedule = day_table()
    else:
        schedule = demo()
    for line in sys.stdin.buffer:
        print(json.dumps(handle(schedule, line), allow_nan=False), flush=True)
