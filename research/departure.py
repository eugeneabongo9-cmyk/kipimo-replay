"""A narrow, read-only departure resolver for one service day, with explicit refusal reasons."""

import json
import re
from dataclasses import dataclass
from datetime import datetime
from types import MappingProxyType

from .agent import Answer

PATTERNS = {
    "en": r"When does MBTA trip ([0-9]{1,16}) on route ([0-9]{1,8}) leave stop ([0-9]{1,16})\?",
    "sw": r"Safari ya MBTA nambari ([0-9]{1,16}) kwenye njia ya ([0-9]{1,8}) inaondoka kituo nambari ([0-9]{1,16}) saa ngapi\?",
}
KEYS = {"language", "question", "trip", "service_date", "snapshot_date"}


@dataclass(frozen=True)
class Departure:
    trip: str
    route: str
    stop: str
    time: str
    sequence: int

    @property
    def source(self):
        return f"{self.trip}/{self.sequence}/{self.stop}"

    def passage(self, lang):
        if lang == "en":
            return f"MBTA trip {self.trip}. Route {self.route}. Stop {self.stop}. Departure {self.time}."
        if lang == "sw":
            return f"Safari ya MBTA nambari {self.trip}. Njia ya {self.route}. Kituo nambari {self.stop}. Inaondoka saa {self.time}."
        raise ValueError("Unknown language")


def decline(reason):
    return {"answer": Answer(None, None, None, "abstain").__dict__, "reason": reason}


def unique(pairs):
    result = {}
    for k, v in pairs:
        if k in result:
            raise ValueError("Duplicate request key")
        result[k] = v
    return result


class Resolver:
    """Index a verified snapshot once. Reject ambiguity instead of taking the last row."""

    def __init__(self, day, records):
        if not re.fullmatch("[0-9]{8}", day):
            raise ValueError("Bad service date")
        datetime.strptime(day, "%Y%m%d")
        index = {}
        for r in records:
            if (
                not isinstance(r, Departure)
                or type(r.sequence) is not int
                or r.sequence < 0
                or any(not re.fullmatch("[0-9]+", v) for v in (r.trip, r.route, r.stop))
                or not re.fullmatch("(?:[01][0-9]|2[0-3]):[0-5][0-9]", r.time)
            ):
                raise ValueError("Bad departure")
            if r.trip in index:
                raise ValueError("Ambiguous trip origin")
            index[r.trip] = r
        self.index = MappingProxyType(index)
        self.day = day

    def resolve(self, r):
        if (
            not isinstance(r, dict)
            or set(r) != KEYS
            or any(type(r[k]) is not str for k in KEYS - {"trip"})
        ):
            return decline("schema")
        if r["trip"] is not None and (
            not isinstance(r["trip"], str) or not re.fullmatch("[0-9]{1,16}", r["trip"])
        ):
            return decline("schema")
        if r["service_date"] != self.day or r["snapshot_date"] != self.day:
            return decline("date_mismatch")
        lang = r["language"]
        if lang not in PATTERNS or len(r["question"]) > 256:
            return decline("unsupported")
        m = re.fullmatch(PATTERNS[lang], r["question"])
        if not m:
            return decline("unsupported")
        trip, route, stop = m.groups()
        if r["trip"] is not None and r["trip"] != trip:
            return decline("trip_conflict")
        match = self.index.get(trip)
        if not match or (match.route, match.stop) != (route, stop):
            return decline("no_exact_origin")
        text = match.passage(lang)
        start = text.rindex(match.time)
        return {
            "answer": Answer(
                match.time, match.source, (start, start + 5), "quoted"
            ).__dict__,
            "reason": "exact_origin",
        }

    def handle(self, raw):
        try:
            if len(raw) > 2048:
                raise ValueError("Large request")
            request = json.loads(raw, object_pairs_hook=unique)
        except (ValueError, TypeError, RecursionError):
            return json.dumps(decline("schema"))
        return json.dumps(self.resolve(request), allow_nan=False)
