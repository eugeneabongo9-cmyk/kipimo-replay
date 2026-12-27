"""Bounded schedule agent with read-only tools, typed evidence and deterministic retry."""

import hashlib
import re
from dataclasses import asdict, dataclass

from .scenarios import Passage, Query


@dataclass(frozen=True)
class Answer:
    value: str | None
    citation: str | None
    span: tuple[int, int] | None
    status: str


def read(doc, constrained=True):
    if not doc:
        return Answer(None, None, None, "empty")
    pattern = r"((?:[01]\d|2[0-3]):[0-5]\d)"
    if constrained:
        pattern = r"(?:Now|Departure|Sasa|Inaondoka saa)\s+" + pattern
    found = list(re.finditer(pattern, doc.text))
    if not found or (constrained and len(found) != 1):
        return Answer(None, None, None, "abstain")
    m = found[0]
    return Answer(m[1], doc.key, m.span(1), "quoted")


def assess(a, docs, gold):
    if a.status == "abstain":
        return (
            a.value is None
            and a.citation is None
            and a.span is None
            and gold == (None, None)
        )
    if a.status != "quoted" or a.citation not in docs or not a.span:
        return False
    left, right = a.span
    text = docs[a.citation].text
    return (
        0 <= left < right <= len(text)
        and text[left:right] == a.value
        and (a.value, a.citation) == gold
    )


class ScheduleAgent:
    """Each instance owns an immutable corpus snapshot and caches only completed calls."""

    def __init__(self, docs, ranked, limit=3, word_budget=96):
        self.docs = docs
        self.ranked = ranked
        self.limit = limit
        self.word_budget = word_budget
        self.memo = {}
        self.calls = 0
        self.corpus = hashlib.sha256(repr(sorted(docs.items())).encode()).hexdigest()

    def answer(self, q, fault=""):
        if (
            not isinstance(q, Query)
            or not re.fullmatch(r"[A-Za-z]+", q.line)
            or not re.fullmatch(r"[A-Za-z0-9]+", q.route)
        ):
            raise ValueError("Invalid tool argument")
        if fault not in ("", "timeout", "retry", "empty", "conflict"):
            raise ValueError("Unknown fault")
        log = []
        used = len(q.text.split())

        def tool(op):
            nonlocal used
            if len(log) >= self.limit:
                raise RuntimeError("step_limit")
            raw = repr((self.corpus, q, op, fault, tuple(self.ranked.get(q.key, ()))))
            key = hashlib.sha256(raw.encode()).hexdigest()
            cached = key in self.memo
            event = {"tool": op, "v": 1, "idempotency_key": key, "cache_hit": cached}
            log.append(event)
            if not cached:
                self.calls += 1
                if fault == "timeout" or (fault == "retry" and len(log) == 1):
                    event["error"] = "timeout"
                    raise TimeoutError()
                if fault == "empty":
                    result = []
                elif op == "search":
                    result = [self.docs[x] for x in self.ranked.get(q.key, ())[:1]]
                elif op == "revision":
                    matches = [
                        doc
                        for doc in self.docs.values()
                        if doc.line == q.line and doc.route == q.route
                    ]
                    last = max((d.revision for d in matches), default=-1)
                    result = [d for d in matches if d.revision == last]
                    if fault == "conflict" and result:
                        result.append(
                            Passage(
                                "conflict", q.line, q.route, last, "Departure 22:15."
                            )
                        )
                else:
                    raise ValueError("Unknown tool")
                self.memo[key] = tuple(result)
            values = self.memo[key]
            used += sum(len(x.text.split()) for x in values)
            event["passages"] = [d.key for d in values]
            if used > self.word_budget:
                raise RuntimeError("budget")
            return values

        try:
            try:
                hits = tool("search")
            except TimeoutError:
                hits = tool("search")
            if not hits:
                raise RuntimeError("empty")
            current = tool("revision")
            if not current:
                raise RuntimeError("empty")
            if len(current) > 1:
                raise RuntimeError("conflict")
            answer = read(current[0])
        except TimeoutError:
            answer = Answer(None, None, None, "timeout")
        except RuntimeError as err:
            answer = Answer(None, None, None, str(err))
        return {"answer": asdict(answer), "actions": log, "words": used}
