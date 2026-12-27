"""Opt-in fetch of public assets. Check every byte count and digest before use."""

import argparse
import hashlib
import json
import os
import tempfile
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CACHE = ROOT / ".cache"
OUT = ROOT / "build"
FILES = json.loads((ROOT / "research/assets.json").read_text())
FILES.update(json.loads((ROOT / "research/field_assets.json").read_text()))
PROTOCOL = json.loads((ROOT / "research/protocol.json").read_text())


def sha(path):
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for b in iter(lambda: stream.read(1048576), b""):
            h.update(b)
    return h.hexdigest()


def check(path, meta):
    if path.stat().st_size != meta["bytes"] or sha(path) != meta["sha256"]:
        raise ValueError(f"Asset size or checksum mismatch: {path.name}")


def assets(profile, download=False):
    paths = {}
    for name, m in FILES.items():
        if m["profile"] != profile:
            continue
        path = CACHE / name
        if not path.is_file():
            if not download:
                raise FileNotFoundError(
                    f"Run python -m research.assets {profile} --fetch after reviewing data terms"
                )
            path.parent.mkdir(exist_ok=True, parents=True)
            with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as temp:
                tmp = Path(temp.name)
                try:
                    with urllib.request.urlopen(m["url"], timeout=120) as resp:
                        while buf := resp.read(1048576):
                            temp.write(buf)
                            if temp.tell() > m["bytes"]:
                                raise ValueError("Unexpected asset size")
                    temp.close()
                    check(tmp, m)
                    os.replace(tmp, path)
                finally:
                    tmp.unlink(missing_ok=True)
        check(path, m)
        paths[path.name] = path
    if not paths:
        raise ValueError("Unknown asset profile")
    return paths


def write_json(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(data, ensure_ascii=False, allow_nan=False, sort_keys=True, indent=2)
        + "\n",
        encoding="utf-8",
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "profiles", nargs="+", choices=sorted({m["profile"] for m in FILES.values()})
    )
    parser.add_argument(
        "--fetch",
        action="store_true",
        help="I reviewed the model and dataset terms in docs/data.md. Download the listed assets.",
    )
    args = parser.parse_args()
    for profile in args.profiles:
        print(
            profile,
            sum(m["bytes"] for m in FILES.values() if m["profile"] == profile),
            "bytes",
        )
        if args.fetch:
            assets(profile, download=True)
