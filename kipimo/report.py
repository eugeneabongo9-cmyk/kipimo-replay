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
    path.write_text(result, encoding="utf8")
