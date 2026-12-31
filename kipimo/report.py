"""Self-contained evidence browser. Render only local, audited fixture runs."""

import html
import json

from .replay import ROOT, fixture


def render(bad, fix, path, *, local=None, reader_local=None, priority_local=None):
    data = {
        "candidate": bad,
        "repair": fix,
        "questions": fixture("questions"),
        "docs": {key: text for key, _, text in fixture("timetables")},
        "gold": fixture("gold"),
    }
    encoded = json.dumps(data, ensure_ascii=True).replace("<", "\\u003c")
    page = (ROOT / "kipimo" / "report.html").read_text(encoding="utf8")
    prompt = (ROOT / ".github" / "prompts" / "kipimo.prompt.md").read_text(
        encoding="utf8"
    )
    result = page.replace("%%PAYLOAD%%", encoded).replace(
        "%%PROMPT%%", html.escape(prompt)
    )
    study = study_data()
    if local is not None:
        study["translation"]["local"] = local
    if reader_local is not None:
        study["readerStudy"]["local"] = reader_local
    if priority_local is not None:
        study["priority"]["local"] = priority_local
    bench = json.dumps(study, ensure_ascii=True, sort_keys=True).replace("<", "\\u003c")
    compiled = (ROOT / "explorer/index.js").read_text(encoding="utf8")
    result = result.replace("%%EXPLORER%%", compiled).replace("%%STUDY%%", bench)
    path.write_text(result, encoding="utf8")


def study_data():
    from research.afriqa import verified as translation_snapshot
    from research.assets import sha
    from research.field_report import verified
    from research.priority import chance
    from research.priority import verified as priority_snapshot
    from research.repair import verified as reader_snapshot
    from research.service_report import verified as service_snapshot

    from .service import CONFIG

    field = verified()

    folder = ROOT / "evidence"

    def read(name):
        return json.loads((folder / f"{name}.json").read_text(encoding="utf8"))

    manifest = read("manifest")
    for name, expected in manifest["published"].items():
        if sha(folder / name) != expected:
            raise ValueError(f"Evidence checksum mismatch: {name}")
    for name in ("protocol", "assets"):
        if sha(ROOT / "research" / (name + ".json")) != manifest[name]:
            raise ValueError("Study versions disagree")
    public = []
    for lang in ["sw", "en"]:
        r = read(f"miracl-{lang}")
        native = read(f"native-{lang}")
        if r["topics"] != native["parity_queries"]:
            raise ValueError("Incomplete parity check")
        public.append(
            {
                "lang": "Swahili · full" if lang == "sw" else "English · one shard",
                "docs": r["documents"],
                "n": r["topics"],
                "hits": r["topics_with_indexed_positive"],
                "ndcg": r["metrics"]["ndcg10"],
                "recall": r["metrics"]["recall20"],
                "python": r["search_p95_ms"],
                "native": native["search_p95_ms"],
            }
        )
    archive = translation_snapshot()
    repair = reader_snapshot(archive)
    priority = priority_snapshot(repair)
    # The browser can draw the entire random envelope without approximating tail quantiles.
    for cohort in priority["cohorts"].values():
        summary = cohort["summary"]
        n = summary["changed"]
        cohort["band"] = [
            chance(n, summary["losses"], i)["range"] for i in range(n + 1)
        ]
    return {
        "priority": priority,
        "readerStudy": {k: repair[k] for k in ("rows", "summary", "events_sha256")},
        "translation": {**archive, "overlap": read("afriqa-overlap")},
        "lab": {"config": CONFIG, "evaluation": service_snapshot()},
        "confidence": confidence_data(field),
        "field": {
            "summary": field["summary"],
            "counts": field["transit"]["counts"],
            "wrong": field["transit"]["swapped_wrong_source"],
            "routes": field["transit"]["routes"],
            "stops": field["transit"]["stops"],
            "rounds": field["load"]["rounds"],
            "hits": {k: v["top1"] for k, v in field["qa"].items()},
        },
        "study": read("study"),
        "ranks": read("ablation"),
        "public": public,
        "reader": read("reader")["summary"],
    }


def confidence_data(field):
    from research.flips import recount
    from research.pilot import check_snapshot
    from research.selective import GRID, metrics, verified

    primary = verified()
    pilot = check_snapshot(primary)

    def projection(bundle):
        summary = bundle["summary"]
        grid = sorted(set(GRID + [summary["threshold_ppm"]]))

        def point(block, retrieval, cut):
            measured = metrics(block, retrieval, cut)
            return [
                measured[k]
                for k in ("intact_answers", "intact_correct", "removed_quotes")
            ]

        return {
            "diagnostic": summary["diagnostic"],
            "locked": summary["threshold_ppm"] / 10000,
            "grid": [t / 10000 for t in grid],
            "n": len(bundle["challenge"]["en"]),
            "bounds": summary["bounds"],
            "curves": {
                lang: [[point(block, r, t) for t in grid] for r in (0, 1)]
                for lang, block in bundle["challenge"].items()
            },
        }

    return {
        "pilot": projection(pilot),
        "primary": projection(primary),
        "paths": {lang: recount(group) for lang, group in field["qa"].items()},
    }
