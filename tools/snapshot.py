"""Freeze a compact public snapshot after the full independent audit."""

from research.assets import OUT, ROOT, sha, write_json
from research.audit import load, public_audit, validate_study


def main():
    target = ROOT / "evidence"
    result = {
        "study_cases": validate_study(),
        "sql_topics": {l: public_audit(l) for l in ("sw", "en")},
    }
    if result != load("audit"):
        raise ValueError("Audit drift")
    names = [
        "miracl-sw",
        "miracl-en",
        "native-sw",
        "native-en",
        "ablation",
        "tokenization",
        "ranker",
        "study",
        "audit",
    ]
    for name in names:
        write_json(target / f"{name}.json", load(name))
    source = load("reader")
    write_json(target / "reader.json", source)
    raw = [
        "ablation-events",
        "pairs",
        "study-events",
        "agent-events",
        "miracl-en-rankings",
        "miracl-sw-rankings",
    ]
    write_json(
        target / "manifest.json",
        {
            "raw_local_artifacts": {f"{k}.json": sha(OUT / f"{k}.json") for k in raw},
            "published": {
                f"{k}.json": sha(target / f"{k}.json") for k in [*names, "reader"]
            },
            "protocol": sha(ROOT / "research/protocol.json"),
            "assets": sha(ROOT / "research/assets.json"),
        },
    )
    print("Verified public snapshot written to evidence/")


if __name__ == "__main__":
    main()
