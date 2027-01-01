"""Execute the offline checks twice, once from a fresh source copy."""

import hashlib
import json
import os
import platform
import re
import shutil
import sqlite3
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BUILD = ROOT / "build"
ARTIFACTS = [
    "candidate.json",
    "repair.json",
    "replay.html",
    "review-audit.json",
    "review-plan.json",
    "review-clean.json",
    "review-loss.json",
    "review-missing.json",
]
INCLUDE = [
    ".github/prompts/kipimo.prompt.md",
    ".github/workflows/controls.yml",
    "Makefile",
    "requirements-field.txt",
    "requirements-repair.txt",
    "requirements-afriqa.txt",
    "requirements-research.txt",
    "tools/verify.py",
    "tools/check_report.py",
    "tools/parity.py",
    "examples/candidate.json",
    "examples/gain.json",
    "examples/signals.json",
    "examples/repair.json",
    "examples/review.csv",
    "examples/review.json",
    "package.json",
    "package-lock.json",
]
for directory, extensions in (
    ("evidence", {".json"}),
    ("explorer", {".js", ".ts", ".json"}),
    ("fixtures", {".json"}),
    ("research", {".json", ".py", ".sql"}),
    ("kipimo", {".py", ".sql", ".html", ".json"}),
    ("tests", {".py"}),
):
    INCLUDE.extend(
        p.relative_to(ROOT).as_posix()
        for p in (ROOT / directory).iterdir()
        if p.is_file() and p.suffix in extensions
    )


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def manifest(base):
    return {name: sha(base / name) for name in sorted(INCLUDE)}


def check(condition, message):
    if not condition:
        raise RuntimeError(message)


def execute(base, name, args, expected, marker, checks, seed):
    run = subprocess.run(
        [sys.executable, "-B", *args],
        cwd=base,
        text=True,
        timeout=90,
        env={**os.environ, "PYTHONHASHSEED": str(seed), "PYTHONPATH": ""},
        capture_output=True,
        check=False,
    )
    output = run.stdout + run.stderr
    check(
        run.returncode == expected and marker in output,
        f"{name} expected {expected} and {marker!r}, got {run.returncode}\n{output}",
    )
    if name == "tests":
        match = re.search(r"Ran (\d+) tests?", output)
        check(
            match and int(match.group(1)) >= 225 and "skipped=" not in output,
            "baseline tests missing or skipped",
        )
    checks.append(
        {
            "check": name,
            "command": ["python3", "-B", *args],
            "expected": expected,
            "actual": run.returncode,
            "marker": marker,
            "status": "PASS",
        }
    )
    print(f"  OK   {name}  (exit {expected})")


def exercise(base, seed):
    checks = []
    build = base / "build"
    execute(
        base,
        "tests",
        ["-m", "unittest", "discover", "-s", "tests", "-v"],
        0,
        "OK",
        checks,
        seed,
    )
    execute(
        base,
        "demo",
        ["-m", "kipimo", "demo"],
        0,
        "Open build/replay.html",
        checks,
        seed,
    )
    for variant, code, marker in (
        ("candidate", 2, "BLOCK_FIXTURE"),
        ("repair", 0, "PASS_FIXTURE"),
    ):
        execute(
            base, variant, ["-m", "kipimo", "gate", variant], code, marker, checks, seed
        )
        execute(
            base,
            variant + " SQL",
            ["-m", "kipimo.audit", variant, f"build/{variant}.json"],
            0,
            "agrees with " + marker,
            checks,
            seed,
        )
    for model, code, expected in (
        ("ranker", 2, "BLOCK"),
        ("agent", 2, "BLOCK"),
        ("guard", 4, "HOLD"),
    ):
        execute(
            base,
            model + " release",
            ["-m", "research.field_report", "--gate", model],
            code,
            model + " " + expected,
            checks,
            seed,
        )
    execute(
        base,
        "service evidence",
        ["-m", "research.service_report"],
        0,
        '"offline": "PASS"',
        checks,
        seed,
    )
    execute(
        base,
        "independent training",
        ["-m", "research.training_replay"],
        0,
        "PASS · optimizer replay",
        checks,
        seed,
    )
    execute(
        base,
        "confidence study",
        ["-m", "research.pilot"],
        0,
        "PASS · paired audit and pilot snapshot",
        checks,
        seed,
    )
    execute(
        base,
        "interval stress test",
        ["-m", "research.interval_check", "--verify"],
        0,
        "PASS · interval stress test",
        checks,
        seed,
    )
    execute(
        base,
        "AfriQA recount",
        ["-m", "research.afriqa"],
        0,
        "PASS · AfriQA paired evidence verified",
        checks,
        seed,
    )
    execute(
        base,
        "reader replacement",
        ["-m", "research.afriqa", "--gate", "01"],
        2,
        "e5 01 BLOCK 4 losses",
        checks,
        seed,
    )
    # Challenge pairing directly, even if the manifest were recomputed.
    translation_fault = """import json
from research.afriqa import HISTORY, validate
rows=json.loads(HISTORY.read_text())["rows"]
rows[0]["e5"]=rows[0]["e5"][:-1]
try:
    validate(rows)
except ValueError as error:
    print(error)
    raise SystemExit(3)
raise RuntimeError("Missing translation observation accepted")"""
    execute(
        base,
        "missing translation",
        ["-c", translation_fault],
        3,
        "Malformed cell code",
        checks,
        seed,
    )
    for name, args, exit_code, message in (
        ("reader recount", [], 0, "PASS · reader evidence verified"),
        ("reader loss veto", ["--gate", "10"], 2, "BLOCK 6 losses across all 295"),
        (
            "reader hold",
            ["--base", "sw", "--gate", "11"],
            4,
            "HOLD 0 losses across all 295",
        ),
    ):
        execute(
            base,
            name,
            ["-m", "research.repair", *args],
            exit_code,
            message,
            checks,
            seed,
        )
    tamper = """import json
from research.repair import HISTORY,review,confirm
study=json.loads(HISTORY.read_text())
payload=review(study,"00","10","gain")
payload["cohort"]["losses"]=0
try:
    confirm(study,payload)
except ValueError as error:
    print(error)
    raise SystemExit(3)
raise RuntimeError("Tampered losses accepted")"""
    execute(
        base, "hidden reader loss", ["-c", tamper], 3, "Changed review", checks, seed
    )
    for name, args, expected, marker in (
        ("priority SQL", [], 0, "PASS · both queues and all budgets agree with SQL"),
        (
            "rank blind inputs",
            ["--rank", "examples/signals.json"],
            0,
            "[101, 104, 103]",
        ),
        (
            "retrieval loss veto",
            ["--gate", "search"],
            2,
            "BLOCK 13 losses in 1000 cases",
        ),
        (
            "translation loss veto",
            ["--gate", "reader"],
            2,
            "BLOCK 6 losses in 295 cases",
        ),
    ):
        execute(
            base,
            name,
            ["-m", "research.priority", *args],
            expected,
            marker,
            checks,
            seed,
        )
    # Construct a genuine review with zero losses in its prefix, then reverse the IDs.
    # Neither a selective view nor its altered copy can clear the release gate.
    prefix = """import json
from pathlib import Path
from research.priority import SNAPSHOT,packet
study=json.loads(SNAPSHOT.read_text())
review=packet(study,"search","new",27)
rows=study["cohorts"]["search"]["rows"]
if any(rows[i]["result"]=="YD" for i in review["ids"]):
    raise ValueError("Negative control unexpectedly includes a loss")
Path("build/no-loss-prefix.json").write_text(json.dumps(review))
review["ids"].reverse()
Path("build/reordered.json").write_text(json.dumps(review))
print("27 queued changes, zero losses in view")"""
    execute(
        base,
        "zero visible losses",
        ["-c", prefix],
        0,
        "27 queued changes, zero losses in view",
        checks,
        seed,
    )
    for filename, exit_code, marker in (
        ("no-loss-prefix", 2, "Verified 27 queued IDs · BLOCK 13 losses"),
        ("reordered", 3, "INVALID Changed review order"),
    ):
        execute(
            base,
            filename,
            ["-m", "research.priority", "--review", f"build/{filename}.json"],
            exit_code,
            marker,
            checks,
            seed,
        )
    execute(
        base,
        "review replay",
        ["-m", "research.review_audit", "--rebuild"],
        0,
        "24 fixed plans matched SQL",
        checks,
        seed,
    )
    check(
        sha(build / "review-audit.json") == sha(base / "evidence/review-audit.json"),
        "Published review plans differ from recomputation",
    )
    execute(
        base,
        "review CSV",
        [
            "-m",
            "kipimo.review",
            "from-csv",
            "examples/review.csv",
            "--batch",
            "trial",
            "--limit",
            "1",
        ],
        0,
        '"batch": "trial"',
        checks,
        seed,
    )
    # Fixed tape for synthetic QA only. Production draws use OS randomness.
    plans = """from pathlib import Path
import json
from kipimo.review import ballot,digest,read
frame=read(Path("examples/review.json"))
record={"schema":"kipimo.review.v1","frame_sha256":digest(frame),"draws":[[0,0,0],[0,0,0]]}
folder=Path("build")
pin=digest(record)
(folder/"review-plan.json").write_text(json.dumps(record))
form=ballot(frame,record,pin)
assert len(form["reviews"])==9
for tag in ("clean","loss","missing"):
    for r in form["reviews"]:
        r["loss"]=tag=="loss" and r["group"]=="sw" and r["id"]==42
    if tag=="missing": form["reviews"].pop()
    (folder/("review-"+tag+".json")).write_text(json.dumps(form))
print("Nine scheduled cases, one small-group veto")"""
    execute(
        base, "review groups", ["-c", plans], 0, "Nine scheduled cases", checks, seed
    )
    pin = hashlib.sha256(
        json.dumps(
            json.loads((build / "review-plan.json").read_text()),
            sort_keys=True,
            separators=(",", ":"),
        ).encode()
    ).hexdigest()
    for tag, code, message in [
        ("clean", 4, '"decision": "HOLD"'),
        ("loss", 2, '"decision": "BLOCK"'),
        ("missing", 3, "INVALID Wrong or incomplete review packet"),
    ]:
        execute(
            base,
            "review " + tag,
            [
                "-m",
                "kipimo.review",
                "verify",
                "examples/review.json",
                "build/review-plan.json",
                "build/review-" + tag + ".json",
                "--pin",
                pin,
            ],
            code,
            message,
            checks,
            seed,
        )
    execute(
        base,
        "review summary",
        [
            "-m",
            "kipimo.review",
            "verify",
            "examples/review.json",
            "build/review-plan.json",
            "build/review-loss.json",
            "--pin",
            pin,
            "--markdown",
        ],
        2,
        "## Kipimo review · BLOCK",
        checks,
        seed,
    )
    paired = ["examples/candidate.json", "examples/gain.json"]
    for flag, code in [([], 0), (["--fail-on-loss"], 2)]:
        execute(
            base,
            "case loss" if flag else "net loss",
            ["-m", "kipimo.compare", *flag, *paired],
            code,
            '"MASKED_LOSS"',
            checks,
            seed,
        )
    # Count actual work independently of the returned map, which collapses duplicate keys.
    deliveries = """from collections import Counter, namedtuple
from queue import SimpleQueue
from research.batch import replay_batch
Case = namedtuple('Case', 'key payload')
inputs = [Case(i, i+1) for i in range(64)]
observed = SimpleQueue()
def run(case):
    observed.put(case.key)
    return case.payload
out = replay_batch(inputs + inputs[::-1] + inputs, run)
calls = Counter()
while not observed.empty():
    calls[observed.get_nowait()] += 1
if calls != Counter(range(64)) or list(out.items()) != list(inputs):
    raise RuntimeError("Repeated work, missing case or output order changed")
try:
    replay_batch(inputs + [Case(63, -1)], run)
except ValueError as error:
    if "Idempotency key" in str(error) and observed.empty():
        print("192 deliveries, 64 executions, conflicting batch rejected before work")
        raise SystemExit(0)
raise RuntimeError("Conflicting key accepted or partially executed")"""
    execute(
        base,
        "duplicate delivery",
        ["-c", deliveries],
        0,
        "192 deliveries, 64 executions, conflicting batch rejected before work",
        checks,
        seed,
    )
    # A corrupt input must fail differently from a valid, rejected release.
    missing = json.loads((build / "candidate.json").read_text(encoding="utf8"))
    missing["events"].pop()
    with tempfile.TemporaryDirectory(dir=build) as tmp:
        broken = Path(tmp) / "missing.json"
        broken.write_text(json.dumps(missing), encoding="utf8")
        execute(
            base,
            "missing cell",
            ["-m", "kipimo.audit", "candidate", str(broken.relative_to(base))],
            3,
            "missing paired event",
            checks,
            seed,
        )
        checks[-1]["command"][-1] = "<temporary candidate.json minus final event>"
    malformed = json.loads((base / "evidence/pilot.json").read_text())
    malformed["challenge"]["sw"].pop()
    with tempfile.TemporaryDirectory(dir=build) as tmp:
        damaged = Path(tmp) / "pilot.json"
        damaged.write_text(json.dumps(malformed))
        probe = """import json,sys
from research.pilot import evaluate
try:
    evaluate(json.load(open(sys.argv[1]))["challenge"],47228)
except ValueError as error:
    print(error)
    raise SystemExit(3)"""
        execute(
            base,
            "dropped family",
            ["-c", probe, str(damaged.relative_to(base))],
            3,
            "Wrong family count",
            checks,
            seed,
        )
        checks[-1]["command"][-1] = "<temporary pilot minus one family>"
    return {
        "seed": seed,
        "checks": checks,
        "artifacts": {name: sha(build / name) for name in ARTIFACTS},
    }


def gate_records(frozen, direct, isolated):
    """Report only what the offline verifier actually checks."""
    digest = hashlib.sha256(json.dumps(frozen, sort_keys=True).encode()).hexdigest()
    by_run = [
        {check["check"]: check for check in item["checks"]}
        for item in (direct, isolated)
    ]
    gates = [
        (
            "G0",
            "demo",
            "demo",
            "Compare source manifests and generated artifacts",
            "Same host and interpreter",
        ),
        (
            "G1",
            "confidence study",
            "dropped family",
            "Check paired inputs and reject incomplete cohorts",
            "Raw public data is checked by the opt-in run",
        ),
        (
            "G2",
            "candidate SQL",
            "repair SQL",
            "Recount both fixture outcomes in SQL",
            "Frozen fixture only",
        ),
        (
            "G3",
            "reader recount",
            "missing translation",
            "Recompute translation contrasts and reject broken pairing",
            "Shared document pools limit inference",
        ),
        (
            "G4",
            "no-loss-prefix",
            "reordered",
            "Enforce the full-cohort veto and reject reordered queue IDs",
            "Descriptive controls only",
        ),
        (
            "G5",
            "tests",
            "duplicate delivery",
            "Check cancellation and timeout controls, then count work under repeated delivery",
            "Live traffic untested",
        ),
        (
            "G6",
            "demo",
            "review replay",
            "Build the report and check all review plans against SQL and an independent probability oracle",
            "Browser and hosted CI are separate checks",
        ),
    ]
    records = []
    for gate, left, right, scope, limit in gates:
        checks = [by_run[0][left], by_run[1][right]]
        records.append(
            {
                "gate": gate,
                "scope": scope,
                "revision": digest,
                "check_a": "pass_a / " + left,
                "check_b": "pass_b / " + right,
                "expected": [c["expected"] for c in checks],
                "observed": [c["marker"] for c in checks],
                "exit_codes": [c["actual"] for c in checks],
                "artifact_paths": [
                    "build/verification.json",
                    "evidence/afriqa.json",
                    "evidence/reader-repair.json",
                    "evidence/priority.json",
                    "evidence/review-audit.json",
                    "build/no-loss-prefix.json",
                    "build/reordered.json",
                    *["build/" + p for p in ARTIFACTS],
                ],
                "status": "PASS",
                "limitation": limit,
            }
        )
    return records


def main():
    BUILD.mkdir(exist_ok=True)
    target = BUILD / "verification.json"
    target.unlink(missing_ok=True)
    frozen = manifest(ROOT)
    print("Pass A · current source")
    direct = exercise(ROOT, 11)
    print("Pass B · isolated copy with a different hash seed")
    with tempfile.TemporaryDirectory(dir=BUILD) as tmp:
        clean = Path(tmp)
        for name in frozen:
            dest = clean / name
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(ROOT / name, dest)
        check(manifest(clean) == frozen, "source mismatch before pass B")
        isolated = exercise(clean, 97)
        check(
            manifest(clean) == frozen == manifest(ROOT), "source changed during checks"
        )
        check(
            direct["artifacts"] == isolated["artifacts"], "outputs are not reproducible"
        )
    evidence = {
        "scope": "offline controls, research contracts and frozen evidence integrity",
        "implementation_sha256": frozen,
        "gates": gate_records(frozen, direct, isolated),
        "python": platform.python_version(),
        "sqlite": sqlite3.sqlite_version,
        "pass_a": direct,
        "pass_b": isolated,
        "status": "PASS",
        "published_field_decisions": json.loads(
            (ROOT / "evidence/field.json").read_text()
        )["summary"]["transit"],
    }
    target.write_text(
        json.dumps(evidence, indent=2, sort_keys=True) + "\n", encoding="utf8"
    )
    print("PASS · identical fixture artifacts. See build/verification.json.")


if __name__ == "__main__":
    main()
