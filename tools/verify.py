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
ARTIFACTS = ["candidate.json", "repair.json", "replay.html"]
INCLUDE = [
    ".github/prompts/kipimo.prompt.md",
    ".github/workflows/controls.yml",
    "Makefile",
    "requirements-field.txt",
    "requirements-research.txt",
    "tools/verify.py",
    "tools/parity.py",
    "package.json",
    "package-lock.json",
]
for directory, extensions in (
    ("evidence", {".json"}),
    ("explorer", {".js", ".ts", ".json"}),
    ("fixtures", {".json"}),
    ("research", {".json", ".py"}),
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
            match and int(match.group(1)) >= 113 and "skipped=" not in output,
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
    return {
        "seed": seed,
        "checks": checks,
        "artifacts": {name: sha(build / name) for name in ARTIFACTS},
    }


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
