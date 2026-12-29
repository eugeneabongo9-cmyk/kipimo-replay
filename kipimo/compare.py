"""Compare exported or external four-cell trace bundles using exact grounded answers."""

import argparse
import json
import sys
from pathlib import Path

from .audit import require, unique

CELLS = ("00", "10", "01", "11")


def nonempty(s):
    return isinstance(s, str) and bool(s.strip())


def inspect(case):
    require(
        case["schema"] == "kipimo.case.v1" and nonempty(case["variant"]),
        "Unsupported case",
    )
    require(
        isinstance(case["question"], list) and len(case["question"]) == 3,
        "Bad question",
    )
    key, lang, question = case["question"]
    require(all(nonempty(s) for s in [key, lang, question]), "Missing question field")
    docs = case["passages"]
    require(
        isinstance(docs, dict)
        and all(nonempty(k) and nonempty(v) for k, v in docs.items()),
        "Bad passage dictionary",
    )
    gold = case["gold"]
    require(
        isinstance(gold, list)
        and len(gold) == 2
        and (gold == [None, None] or all(nonempty(x) for x in gold)),
        "Invalid gold pair",
    )
    if gold[1] in docs:
        require(gold[0] in docs[gold[1]], "Unsupported reference answer")
    seen = {}
    contexts = {}
    for row in case["events"]:
        c = row["cell"]
        require(
            c in CELLS and c not in seen and (row["id"], row["lang"]) == (key, lang),
            "Mismatched or duplicate observation",
        )
        hits = row["hits"]
        require(
            isinstance(hits, list)
            and len(set(hits)) == len(hits)
            and all(x in docs for x in hits),
            "Missing or duplicate evidence",
        )
        require(
            contexts.setdefault(c[0], hits) == hits, "Context differs between readers"
        )
        a, d = row["answer"], row["citation"]
        require(
            (a is None or nonempty(a)) and (d is None or nonempty(d)),
            "Invalid output type",
        )
        status = row.get("status", "ok")
        require(status in ("ok", "timeout", "invalid", "error"), "Unknown trial status")
        supported = (a is None and d is None) or (
            a is not None and d in hits and a in docs[d]
        )
        seen[c] = int(supported and [a, d] == gold and status == "ok")
    require(len(seen) == 4, "Incomplete replay")
    return key, lang, seen


def loss_pattern(cells):
    """Which partial rollback recovered a success in this four-cell replay?"""
    if cells["10"] and cells["01"]:
        return "either_rollback"
    if cells["01"]:
        return "restore_search"
    if cells["10"]:
        return "restore_reader"
    return "restore_both"


def compare(items):
    grouped = {}
    seen = set()
    variants = set()
    for case in items:
        key, lang, scores = inspect(case)
        require((lang, key) not in seen, "Duplicate case")
        seen.add((lang, key))
        variants.add(case["variant"])
        block = grouped.setdefault(
            lang,
            {
                "n": 0,
                **dict.fromkeys(CELLS, 0),
                "lost_ids": [],
                "gained_ids": [],
                "rollback": {},
            },
        )
        block["n"] += 1
        if scores["00"] > scores["11"]:
            block["lost_ids"].append(key)
            block["rollback"][key] = loss_pattern(scores)
        elif scores["11"] > scores["00"]:
            block["gained_ids"].append(key)
        for c, value in scores.items():
            block[c] += value
    require(len(variants) == 1, "Use a nonempty set with a single candidate version")
    for block in grouped.values():
        base, search, reader, both = (block[c] for c in CELLS)
        block["lost_ids"].sort()
        block["gained_ids"].sort()
        lost = len(block["lost_ids"])
        block.update(
            gains=len(block["gained_ids"]),
            losses=lost,
            negative_flip_rate=lost / block["n"],
            lost_fraction_of_baseline=lost / base if base else None,
            search_effect=search - base,
            reader_effect=reader - base,
            interaction=both - reader - search + base,
            total=both - base,
            search_with_new_reader=both - reader,
            reader_with_new_search=both - search,
        )
    losses = sorted(k for k, b in grouped.items() if b["total"] < 0)
    masked = sorted(k for k, b in grouped.items() if b["total"] >= 0 and b["losses"])
    return {
        "masked_losses": masked,
        "variant": next(iter(variants)),
        "languages": grouped,
        "regressions": losses,
        "outcome": "REGRESSION"
        if losses
        else "MASKED_LOSS"
        if masked
        else "NO_OBSERVED_LOSS",
        "scope": "descriptive counts only",
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("files", type=Path, nargs="+")
    parser.add_argument(
        "--fail-on-loss",
        action="store_true",
        help="Exit 2 if any previously correct case fails, even if language totals improve.",
    )
    args = parser.parse_args()
    try:
        result = compare(
            json.loads(f.read_bytes(), object_pairs_hook=unique) for f in args.files
        )
    except (ValueError, KeyError, IndexError, TypeError, OSError, RecursionError) as e:
        print(f"INVALID: {e}", file=sys.stderr)
        return 3
    print(json.dumps(result, indent=2, sort_keys=True))
    return (
        2
        if result["regressions"] or (args.fail_on_loss and result["masked_losses"])
        else 0
    )


if __name__ == "__main__":
    raise SystemExit(main())
