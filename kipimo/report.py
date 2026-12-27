"""Self-contained evidence browser. Render only local, audited fixture runs."""

import html
import json

from .replay import ROOT, fixture


def render(bad, fix, path):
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
    bench = json.dumps(study_data(), ensure_ascii=True, sort_keys=True).replace(
        "<", "\\u003c"
    )
    compiled = (ROOT / "explorer/index.js").read_text(encoding="utf8")
    result = result.replace("%%STUDY%%", bench).replace("%%EXPLORER%%", compiled)
    path.write_text(result, encoding="utf8")


def study_data():
    from research.assets import sha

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
    return {
        "study": read("study"),
        "ranks": read("ablation"),
        "public": public,
        "reader": read("reader")["summary"],
    }
