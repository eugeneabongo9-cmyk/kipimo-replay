"""Make two counterbalanced local ballots and reconcile them without altering a metric."""

import argparse
import json
import re
import secrets
from pathlib import Path

from kipimo.audit import unique

from .afriqa_run import DATA, EXTRA, require
from .assets import CACHE, ROOT, check, sha
from .field_qa import digest
from .repair import verified
from .repair_run import WORK

DEST = WORK / "review"
SLOTS = ("A", "B")
MODELS = ("opus", "nllb")
RUBRIC = {
    "meaning": ["preserved", "changed", "unclear"],
    "answer": ["supported", "partial", "unsupported", "unclear"],
}
VERSION = "kipimo.blind.v1"


def candidates():
    """Include all four old regressions plus every new OPUS-to-NLLB loss."""
    study = verified()
    path = WORK / "events.json"
    require(sha(path) == study["events_sha256"], "Local events differ")
    check(CACHE / DATA, json.loads(EXTRA.read_text())[DATA])
    rows = [
        json.loads(line)
        for line in (CACHE / DATA).read_text(encoding="utf8").splitlines()
    ]
    docs = {digest(r["context"]): r["context"] for r in rows}
    raw = json.loads(path.read_text(encoding="utf8"))["replay"]
    examples = {}
    for gold, record, ev in zip(rows, study["rows"], raw, strict=True):
        i = record["id"]
        require(i == ev["id"] == int(gold["id"]), "Wrong case")
        if (record["original"] == "Y" and record["cells"][0] != "Y") or record["cells"][
            :2
        ] == "YS":
            body = docs[ev["src"]]
            variants = []
            for model, span in zip(MODELS, ev["spans"][:2], strict=True):
                variants.append([ev[model], body[span[0] : span[1]] if span else ""])
            examples[i] = [gold["question_lang"], body, variants]
    return examples


def packet(cases, salt, slot):
    require(slot in SLOTS and re.fullmatch(r"[0-9a-f]{32}", salt), "Invalid packet key")
    # Separate case order per reviewer. Both slots see each variant on opposite sides.
    order = sorted(cases, key=lambda i: digest(f"{salt}/{slot}/{i}"))
    swapped = set(
        sorted(cases, key=lambda i: digest(f"{salt}/swap/{i}"))[: len(cases) // 2]
    )
    prompts = []
    key = {}
    for i in order:
        sw, body, variants = cases[i]
        flip = int((i in swapped) != (slot == "B"))
        alias = digest(f"{salt}/key/{slot}/{i}")[:14]
        require(alias not in key, "Ambiguous alias")
        prompts.append(
            {
                "key": alias,
                "sw": sw,
                "source": body,
                "choices": [variants[flip], variants[1 - flip]],
            }
        )
        key[alias] = (i, flip)
    payload = {"schema": VERSION, "slot": slot, "rubric": RUBRIC, "items": prompts}
    payload["batch"] = digest(json.dumps(payload, sort_keys=True))
    return payload, key


def render(payload):
    template = (ROOT / "kipimo/ballot.html").read_text(encoding="utf8")
    return template.replace(
        "%%DATA%%", json.dumps(payload, ensure_ascii=True).replace("<", "\\u003c")
    )


def parse(ballot, payload, key):
    require(
        type(ballot) is dict
        and set(ballot) == {"slot", "schema", "batch", "votes"}
        and all(ballot[k] == payload[k] for k in ("slot", "schema", "batch")),
        "Wrong reviewer slot or packet",
    )
    votes = ballot["votes"]
    require(
        type(votes) is dict and votes.keys() == key.keys(),
        "Incomplete or unrecognized cases",
    )
    out = {}
    for alias, pair in votes.items():
        i, flip = key[alias]
        require(type(pair) is list and len(pair) == 2, "Missing variant")
        for side, score in enumerate(pair):
            require(
                type(score) is dict
                and score.keys() == RUBRIC.keys()
                and all(score[k] in allowed for k, allowed in RUBRIC.items()),
                "Invalid or missing rating",
            )
            out[i, MODELS[side ^ flip]] = score
    return out


def reconcile(first, second):
    require(first.keys() == second.keys() and len(first) > 0, "Unpaired ratings")
    out = {"production": "HOLD", "per_dimension": {}, "needs_review": []}
    for dim in RUBRIC:
        agree = 0
        for key in sorted(first):
            x, y = first[key][dim], second[key][dim]
            agree += x == y
            if x != y or x == "unclear":
                out["needs_review"].append(
                    {
                        "id": key[0],
                        "translator": key[1],
                        "dimension": dim,
                        "votes": [x, y],
                    }
                )
        out["per_dimension"][dim] = {"equal": agree, "total": len(first)}
    return out


def load(path):
    with path.open("rb") as f:
        data = f.read(65537)
    require(len(data) <= 65536, "Oversize ballot")
    return json.loads(data, object_pairs_hook=unique)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    commands = cli.add_subparsers(dest="cmd", required=True)
    commands.add_parser("prepare")
    check_cmd = commands.add_parser("compare")
    check_cmd.add_argument("votes", nargs=2, type=Path)
    args = cli.parse_args()
    try:
        cases = candidates()
        private = DEST / "assignment.key"
        if args.cmd == "prepare":
            DEST.mkdir(parents=True, exist_ok=True, mode=0o700)
            if not private.exists():
                with private.open("x") as stream:
                    stream.write(secrets.token_hex(16))
            for slot in SLOTS:
                html = render(packet(cases, private.read_text(), slot)[0])
                output = DEST / f"reader-{slot}.html"
                if output.exists():
                    require(
                        output.read_text(encoding="utf8") == html,
                        "Existing review file differs",
                    )
                else:
                    with output.open("x", encoding="utf8") as f:
                        f.write(html)
            print(
                "Prepared two local forms for",
                len(cases),
                "cases in",
                DEST,
                "· no votes collected",
            )
        else:
            parsed = [
                parse(load(path), *packet(cases, private.read_text(), slot))
                for slot, path in zip(SLOTS, args.votes, strict=True)
            ]
            print(json.dumps(reconcile(*parsed), indent=2))
        return 0
    except (ValueError, KeyError, TypeError, OSError, RecursionError) as e:
        print("INVALID", e)
        return 3


if __name__ == "__main__":
    raise SystemExit(main())
