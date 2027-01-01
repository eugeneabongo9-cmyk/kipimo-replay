"""One fixed, independently drawn review per group. No trace text is needed."""

import argparse
import csv
import hashlib
import io
import json
import math
import re
import secrets
import sys
from pathlib import Path

MAX_CASES = 10_000
MAX_GROUPS = 20
SCHEMA = "kipimo.review.v1"


def require(condition, message):
    if not condition:
        raise ValueError(message)


def integer(x, low=0, high=MAX_CASES):
    return type(x) is int and low <= x <= high


def upper(size, draws, hits, groups=1):
    """95% simultaneous upper bound on losses LEFT after sampling the remainder."""
    require(
        integer(size)
        and integer(draws, 0, size)
        and integer(hits, 0, draws)
        and integer(groups, 1, MAX_GROUPS),
        "Invalid sample counts",
    )
    if hits == draws:
        return size - draws
    ways = math.comb(size, draws)

    def possible(unseen):
        total = hits + unseen
        # Start at the observed count and sum the hypergeometric lower tail.
        # Neighboring masses differ by a rational factor. Keep integers throughout.
        term = math.comb(total, hits) * math.comb(size - total, draws - hits)
        subtotal = term
        for j in range(hits, max(0, draws + total - size), -1):
            if subtotal * 20 * groups > ways:
                return True
            term = (
                term
                * j
                * (size - total - draws + j)
                // ((total - j + 1) * (draws - j + 1))
            )
            subtotal += term
        return subtotal * 20 * groups > ways

    lo, hi = 0, size - draws
    while lo < hi:
        mid = (lo + hi + 1) // 2
        if possible(mid):
            lo = mid
        else:
            hi = mid - 1
    return lo


def minimum(size, limit, groups=1):
    """Smallest fixed audit that could meet the missed-loss limit if clean."""
    require(
        integer(size) and integer(limit) and integer(groups, 1, MAX_GROUPS),
        "Invalid planning inputs",
    )
    if size <= limit:
        return 0
    # With limit+1 hidden losses, chance of missing all must be <= .05/groups.
    losses = limit + 1
    ways = math.comb(size, losses)
    lo, hi = 0, size
    while lo < hi:
        mid = (lo + hi) // 2
        if math.comb(size - mid, losses) * 20 * groups <= ways:
            hi = mid
        else:
            lo = mid + 1
    return lo


def canonical(data):
    return json.dumps(data, sort_keys=True, separators=(",", ":"), allow_nan=False)


def digest(data):
    return hashlib.sha256(canonical(data).encode()).hexdigest()


def read(path):
    def unique(pairs):
        out = {}
        for key, value in pairs:
            require(key not in out, "Duplicate JSON field")
            out[key] = value
        return out

    def invalid(_):
        raise ValueError("Non-finite number")

    with path.open("rb") as src:
        raw = src.read(4_000_001)
    require(len(raw) <= 4_000_000, "File exceeds 4 MB")
    return json.loads(
        raw.decode("utf8"), object_pairs_hook=unique, parse_constant=invalid
    )


def fields(data, *keys):
    require(
        type(data) is dict and data.keys() == set(keys), "Unexpected or missing fields"
    )


def slug(value):
    return type(value) is str and re.fullmatch("[a-z][a-z0-9_-]{0,31}", value)


def specs(frame):
    """The first targeted IDs are a census. All other IDs form the audit frame."""
    fields(frame, "batch", "groups")
    rows = frame["groups"]
    require(
        slug(frame["batch"]) and type(rows) is list and 1 <= len(rows) <= MAX_GROUPS,
        "Invalid batch or group count",
    )
    sizes, names = [], set()
    total = 0
    for row in rows:
        fields(row, "name", "targeted", "limit", "random", "ids")
        name, ids = row["name"], row["ids"]
        require(slug(name) and name not in names, "Invalid or duplicate group")
        names.add(name)
        require(
            type(ids) is list
            and 1 <= len(ids) <= MAX_CASES
            and all(integer(i, 0, 2**52 - 1) for i in ids)
            and len(set(ids)) == len(ids),
            "Expected distinct numeric IDs within each group",
        )
        total += len(ids)
        require(total <= MAX_CASES, "Batch exceeds 10000 cases")
        k = row["targeted"]
        require(
            integer(k, 0, len(ids)) and integer(row["limit"]), "Invalid group policy"
        )
        size = len(ids) - k
        n = row["random"]
        if n == "auto":
            n = minimum(size, row["limit"], len(rows))
        require(integer(n, 0, size), "Invalid random count")
        sizes.append((size, n))
    return sizes


def select(pool, offsets):
    """Replay partial Fisher–Yates. Each offset addresses the remaining pool."""
    rest = list(pool)
    sample = []
    for idx in offsets:
        require(integer(idx, 0, len(rest) - 1), "Invalid draw")
        sample.append(rest[idx])
        rest[idx] = rest[-1]
        rest.pop()
    return sample


def plan(frame):
    counts = specs(frame)
    return {
        "schema": SCHEMA,
        "frame_sha256": digest(frame),
        "draws": [
            [secrets.randbelow(size - i) for i in range(n)] for size, n in counts
        ],
    }


def selections(frame, record, pin):
    counts = specs(frame)
    fields(record, "schema", "frame_sha256", "draws")
    require(
        record["schema"] == SCHEMA and record["frame_sha256"] == digest(frame),
        "Batch differs from frozen plan",
    )
    require(digest(record) == pin, "Plan differs from independent pin")
    tapes = record["draws"]
    require(type(tapes) is list and len(tapes) == len(counts), "Wrong number of groups")
    chosen = []
    for group, (_, n), tape in zip(frame["groups"], counts, tapes, strict=True):
        require(type(tape) is list and len(tape) == n, "Draw count changed")
        k = group["targeted"]
        ids = group["ids"]
        chosen.append((group, ids[:k], select(ids[k:], tape)))
    return chosen


def ballot(frame, record, pin):
    # Conceal the ranking and draw source, even when input IDs are not sorted.
    rows = [
        {"group": g["name"], "id": i, "loss": None}
        for g, targeted, sample in selections(frame, record, pin)
        for i in sorted(targeted + sample)
    ]
    return {"plan_sha256": pin, "reviews": rows}


def score(frame, record, form, pin):
    expected = ballot(frame, record, pin)
    fields(form, "plan_sha256", "reviews")
    rows = form["reviews"]
    require(
        form["plan_sha256"] == pin
        and type(rows) is list
        and len(rows) == len(expected["reviews"]),
        "Wrong or incomplete review packet",
    )
    marks = {}
    for row, want in zip(rows, expected["reviews"], strict=True):
        fields(row, "group", "id", "loss")
        require(
            integer(row["id"], 0, 2**52 - 1)
            and row["group"] == want["group"]
            and row["id"] == want["id"]
            and type(row["loss"]) is bool,
            "Missing judgment or substituted case",
        )
        marks[row["group"], row["id"]] = row["loss"]

    parts = []
    groups = len(frame["groups"])
    for g, targeted, sample in selections(frame, record, pin):
        name = g["name"]
        size = len(g["ids"]) - len(targeted)
        hits = sum(marks[name, i] for i in sample)
        bound = upper(size, len(sample), hits, groups)
        parts.append(
            {
                "group": name,
                "cases": len(g["ids"]),
                "targeted": len(targeted),
                "targeted_losses": sum(marks[name, i] for i in targeted),
                "random": len(sample),
                "random_losses": hits,
                "unreviewed": size - len(sample),
                "max_unseen": bound,
                "limit": g["limit"],
                "within_limit": bound <= g["limit"],
            }
        )
    losses = sum(marks.values())
    return {
        "schema": SCHEMA,
        "batch": frame["batch"],
        "plan_sha256": pin,
        "ratings_sha256": digest(form),
        "groups": parts,
        "reviewed": len(rows),
        "observed_losses": losses,
        "max_unseen": sum(g["max_unseen"] for g in parts),
        "within_limit": all(g["within_limit"] for g in parts),
        "confidence": "95% simultaneous, fixed sample, correct labels assumed",
        "decision": "BLOCK" if losses else "HOLD",
        "production": "HOLD",
    }


def prepare(frame, folder):
    record = plan(frame)
    pin = digest(record)
    blank = ballot(frame, record, pin)
    require(blank["reviews"], "Choose at least one case to review")
    template = Path(__file__).with_name("review.html").read_text(encoding="utf8")
    page = template.replace("%%RATINGS%%", canonical(blank).replace("<", "\\u003c"))
    folder.mkdir(mode=0o700, parents=True, exist_ok=False)
    for name, item in [("plan", record), ("ratings", blank)]:
        (folder / (name + ".json")).write_text(
            json.dumps(item, indent=2) + "\n", encoding="utf8"
        )
    (folder / "review.html").write_text(page, encoding="utf8")
    return pin


def from_csv(path, batch, limit):
    """Stable priority partition per group. Refuse extra columns and free text."""
    grouped = {}
    with path.open("rb") as src:
        raw = src.read(4_000_001)
    require(len(raw) <= 4_000_000, "File exceeds 4 MB")
    try:
        reader = csv.reader(
            io.StringIO(raw.decode("utf-8-sig"), newline=""), strict=True
        )
        require(
            next(reader, None) == ["group", "id", "priority"],
            "Expected exactly group,id,priority",
        )
        for number, row in enumerate(reader, 1):
            require(
                number <= MAX_CASES and len(row) == 3, "Bad row width or too many cases"
            )
            name, key, flag = row
            require(
                slug(name)
                and flag in ("0", "1")
                and re.fullmatch("0|[1-9][0-9]{0,15}", key),
                f"Invalid case at CSV record {number}",
            )
            priority, other = grouped.setdefault(name, ([], []))
            require(len(grouped) <= MAX_GROUPS, "Too many groups")
            (priority if flag == "1" else other).append(int(key))
    except (csv.Error, UnicodeError) as exc:
        raise ValueError("Invalid UTF-8 CSV") from exc
    frame = {
        "batch": batch,
        "groups": [
            {
                "name": name,
                "targeted": len(first),
                "random": "auto",
                "limit": limit,
                "ids": first + rest,
            }
            for name, (first, rest) in sorted(grouped.items())
        ],
    }
    specs(frame)
    return frame


def markdown(report):
    """Aggregate-only text for a private CI job summary or a decision record."""
    lines = [
        "## Kipimo review · " + report["decision"],
        "",
        (
            f"{report['reviewed']} cases reviewed, {report['observed_losses']} observed losses. "
            f"The simultaneous 95% upper bound is {report['max_unseen']} unseen losses."
        ),
        "",
        "| Group | Cases | Priority | Random | Priority losses | Random losses | Unseen bound | Limit |",
        "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    for row in report["groups"]:
        lines.append(
            f"| `{row['group']}` | {row['cases']} | {row['targeted']} | {row['random']} | "
            f"{row['targeted_losses']} | {row['random_losses']} | {row['max_unseen']} | {row['limit']} |"
        )
    lines.extend(
        [
            "",
            "Each upper bound is within the requested limit."
            if report["within_limit"]
            else "At least one bound exceeds its limit.",
            "One fixed draw per group and accurate labels are assumed. Live approval remains on hold.",
            "",
            f"Plan `{report['plan_sha256']}`",
            "",
            f"Ratings `{report['ratings_sha256']}`",
        ]
    )
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="action", required=True)
    convert = commands.add_parser(
        "from-csv", help="Convert group,id,priority to a JSON frame on stdout"
    )
    convert.add_argument("file", type=Path)
    convert.add_argument("--batch", required=True)
    convert.add_argument(
        "--limit", type=int, required=True, help="Maximum missed losses per group"
    )
    create = commands.add_parser("plan", help="Draw once into a new private directory")
    create.add_argument("frame", type=Path)
    create.add_argument("folder", type=Path)
    verify = commands.add_parser(
        "verify", help="Rebuild the draw and check all judgments"
    )
    for name in ("frame", "plan", "ratings"):
        verify.add_argument(name, type=Path)
    verify.add_argument(
        "--pin", required=True, help="Plan SHA-256 recorded before review"
    )
    verify.add_argument(
        "--markdown",
        action="store_true",
        help="Print a table of group results for private CI",
    )
    args = parser.parse_args()
    try:
        if args.action == "from-csv":
            print(json.dumps(from_csv(args.file, args.batch, args.limit), indent=2))
            return 0
        frame = read(args.frame)
        if args.action == "plan":
            print(prepare(frame, args.folder))
            return 0
        result = score(frame, read(args.plan), read(args.ratings), args.pin)
        print(markdown(result) if args.markdown else json.dumps(result, indent=2))
        return 2 if result["decision"] == "BLOCK" else 4
    except FileExistsError:
        print(
            "INVALID Review directory already exists. Keep the first draw.",
            file=sys.stderr,
        )
    except OSError:
        print("INVALID Could not read or write the review files", file=sys.stderr)
    except (UnicodeError, json.JSONDecodeError):
        print("INVALID Expected a UTF-8 JSON file", file=sys.stderr)
    except (ValueError, RecursionError) as exc:
        print("INVALID", exc, file=sys.stderr)
    return 3


if __name__ == "__main__":
    raise SystemExit(main())
