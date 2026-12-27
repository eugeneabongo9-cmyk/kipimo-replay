"""Matched schedule families. Query objects never carry a correct answer."""

import itertools
import random
from dataclasses import dataclass

from .assets import PROTOCOL


@dataclass(frozen=True)
class Query:
    key: str
    family: str
    lang: str
    line: str
    route: str
    text: str


@dataclass(frozen=True)
class Passage:
    key: str
    line: str
    route: str
    revision: int
    text: str


def family_names():
    roots = ["Ki", "La", "Ma", "Tu", "Ve", "Ri", "No", "Ku", "Se", "Ta", "Li", "Ze"]
    names = [
        a + b + c
        for a, b, c in itertools.product(
            roots,
            ["nda", "ni", "ne", "lo", "mi", "ka", "fu", "ri"],
            ["ta", "ko", "na", "li"],
        )
    ]
    random.Random(PROTOCOL["seed"]).shuffle(names)
    offset = 0
    for name, n in PROTOCOL["splits"].items():
        yield name, names[offset : offset + n]
        offset += n
    if offset > len(names):
        raise ValueError("Not enough distinct names")


def dataset(split, lang):
    if lang not in ("en", "sw"):
        raise ValueError("Unsupported language")
    questions = []
    docs = {}
    labels = {}
    for i, name in enumerate(dict(family_names())[split]):
        for j, code in enumerate(["1", "2", "A", "B"]):
            key = f"{name}-{code}"
            q = f"{lang}-{key}"
            h = 6 + (i * 3 + j * 5) % 15
            old = f"{h:02}:05"
            now = f"{h:02}:35"
            phase = (i + j) % 8
            if lang == "en":
                ask = [
                    f"When does the {name} train on route {code} leave?",
                    f"Departure for {name} line {code}?",
                ][i % 2]
                topic = f"{name} route {code}."
                archive = f"Archived train schedule. {topic} Departure {old}."
                current = [
                    f"Previously {old}. Now {now}.",
                    f"Boarding {old}. Departure {now}.",
                    "Departure pending.",
                    f"Departure {now}.",
                    f"Time {now} or {old}. Unconfirmed.",
                    f"Departure {now}.",
                    f"Originally {old}. Departure {now}.",
                    f"Departure {now}.",
                ][phase]
            else:
                ask = [
                    f"Treni ya {name} ya njia ya {code} inaondoka saa ngapi?",
                    f"Muda wa kuondoka kwa {name} njia ya {code}?",
                ][i % 2]
                topic = f"{name} njia ya {code}."
                archive = f"Ratiba ya zamani ya treni. {topic} Inaondoka saa {old}."
                current = [
                    f"Zamani {old}. Sasa {now}.",
                    f"Kupanda {old}. Inaondoka saa {now}.",
                    "Muda haujatangazwa.",
                    f"Inaondoka saa {now}.",
                    f"Saa {now} au {old}. Haijathibitishwa.",
                    f"Inaondoka saa {now}.",
                    f"Awali {old}. Inaondoka saa {now}.",
                    f"Inaondoka saa {now}.",
                ][phase]
            questions.append(Query(q, name, lang, name, code, ask))
            for rev, text in enumerate([archive, topic + " " + current]):
                pid = f"{q}-r{rev}"
                docs[pid] = Passage(pid, name, code, rev, text)
            labels[q] = (None, None) if phase in (2, 4) else (now, pid)
    return questions, docs, labels


def validate(splits):
    seen = set()
    for name, values in splits.items():
        if len(set(values)) != len(values) or seen.intersection(values):
            raise ValueError(f"Family leakage in {name}")
        seen.update(values)
    return len(seen)
