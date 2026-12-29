"""Optional offline browser check. Requires Playwright and an installed Chromium."""

import argparse
import json
import tempfile
from pathlib import Path

from kipimo.compare import compare
from research.assets import ROOT


def require(ok, message):
    if not ok:
        raise ValueError(message)


def inspect(page, width, report):
    problems = []
    page.on("pageerror", lambda error: problems.append(str(error)))
    page.on(
        "request",
        lambda req: (
            problems.append(req.url)
            if req.url.startswith(("https:", "http:"))
            else None
        ),
    )
    page.goto(report.as_uri(), wait_until="load")

    def get(name):
        return page.locator("#" + name)

    def text(name):
        return get(name).inner_text()

    def width_check():
        require(
            page.evaluate("document.documentElement.scrollWidth") <= width,
            "Viewport overflow",
        )

    require(get("confidence-lab").is_visible(), "Missing report")
    width_check()
    require(text("method-delta") == "16.0 fewer", "Default search difference")
    get("confidence").focus()
    page.keyboard.press("End")
    require(text("confidence-value") == "100%", "Keyboard slider")
    require(text("method-delta") == "about the same number of", "Tied policies")
    page.keyboard.press("Home")
    require(text("confidence-value") == "0%", "Minimum cutoff")
    get("conf-reset").click()
    require(text("confidence-value") == "4.7228%", "Pilot reset")
    require(
        get("benefit").evaluate(
            "(el) => el.offsetHeight <= 1 + parseFloat(getComputedStyle(el).lineHeight)"
        ),
        "The result must fit on one line",
    )
    total = 0
    for study, file in (("primary", "selective"), ("pilot", "pilot")):
        get("cohort-select").select_option(study)
        sample = json.loads((ROOT / f"evidence/{file}.json").read_text())
        for lang in ("en", "sw"):
            get("conf-" + lang).click()
            for search in (0, 1):
                get("retriever").select_option(str(search))
                rows = sample["challenge"][lang]
                # Read every grid point in the compiled UI, compare to compact decisions.
                results = page.evaluate("""() => {
                  const s=document.getElementById('confidence'), out=[];
                  for(let i=0;i<=Number(s.max);i++){
                    s.value=String(i);
                    s.dispatchEvent(new Event("input"));
                    out.push(["confidence-value","correct-actions","foregone","prevented",
                              "coverage","quote-risk","benefit"].map(id=>document.getElementById(id).textContent).concat(document.getElementById("method-delta").dataset.change));
                  }
                  return out;
                }""")
                require(len(results) == (22 if study == "pilot" else 21), "Grid length")
                for cut, decisions, lost, saved, cov, risk, delta, gap in results:
                    t = round(float(cut[:-1]) * 10000)
                    n = len(rows)
                    clean = [r[search] for r in rows if r[search]]
                    withdrawn = [r[2 + search] for r in rows if r[2 + search]]
                    exact = sum(p[0] for p in clean if p[2] >= t)
                    quoted = sum(p[2] >= t for p in clean)
                    bad = sum(p[2] >= t for p in withdrawn)
                    removed = len(withdrawn) - bad
                    cost = sum(p[0] for p in clean) - exact
                    require(
                        decisions == f"{exact + n - bad} / {2 * n}"
                        and int(lost) == cost
                        and int(saved) == removed,
                        "UI counts disagree",
                    )
                    require(
                        abs(float(cov[:-1]) - 100 * quoted / n) < 0.051,
                        "Wrong coverage",
                    )
                    if bad + quoted:
                        require(
                            abs(float(risk[:-1]) - 100 * (1 - exact / (bad + quoted)))
                            < 0.051,
                            "Wrong conditional error",
                        )
                    else:
                        require(risk == "No quotes", "All-abstain risk undefined")
                    require(
                        abs(float(delta) - (removed - cost) * 50 / n) < 0.051,
                        "Wrong net effect",
                    )
                    successes = [
                        sum(r[j] and r[j][2] >= t and r[j][0] or 0 for r in rows)
                        + sum(not r[j + 2] or r[j + 2][2] < t for r in rows)
                        for j in (0, 1)
                    ]
                    require(
                        abs(float(gap) - 50 * (successes[1] - successes[0]) / n)
                        < 0.051,
                        "Wrong comparison of retrieval methods",
                    )
                    total += 1
                width_check()
    get("conf-reset").click()
    get("absence").focus()
    page.keyboard.press("Home")
    require(float(text("benefit")) <= 0, "No absent sources")
    require(text("method-delta") == "9.3 more", "Intact search difference")
    page.keyboard.press("End")
    require(text("method-delta") == "36.0 fewer", "Withdrawn search difference")
    require(float(text("benefit")) >= 0, "All absent")
    for tab in ("field", "results", "lab", "replay"):
        get(tab + "-tab").click()
        require(get(tab).is_visible(), "Navigation")
        width_check()
        if tab == "field":
            get("upgrade-path").select_option("01-11")
            require(
                get("path-rows").locator("tr").nth(1).locator("td").all_text_contents()
                == ["Kiswahili", "165", "197", "37", "5"],
                "Hidden losses",
            )
        if tab == "lab":
            get("lab-sw").click()
            page.locator('[data-preset="midnight"]').click()
            require(text("lab-clock") == "00:12", "Midnight case")
            page.locator('[data-preset="conflict"]').click()
            require(text("lab-source") == "trip_conflict", "Rejected contradiction")
    get("pick").select_option("SW-02")
    for mode, clock in [("candidate", "06:10"), ("repair", "06:40")]:
        get(mode).click()
        require(
            clock in page.locator(".source").nth(1).inner_text(), "Bad fixture source"
        )
        with page.expect_download() as download:
            get("export").click()
        with tempfile.TemporaryDirectory() as d:
            case = Path(d) / "export.json"
            download.value.save_as(case)
            report = compare([json.loads(case.read_text())])
            require(
                bool(report["regressions"]) == (mode == "candidate"),
                "Export score changed",
            )
    get("open").click()
    page.keyboard.press("Escape")
    require(not get("dialog").is_visible() and not problems, str(problems))
    print(
        "PASS",
        width,
        "px",
        total,
        "settings; navigation, case export and keyboard",
        flush=True,
    )


def main():
    from playwright.sync_api import sync_playwright

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--chromium", type=Path)
    parser.add_argument("--report", type=Path, default=ROOT / "build/replay.html")
    args = parser.parse_args()
    with sync_playwright() as p:
        browser = p.chromium.launch(
            executable_path=str(args.chromium.resolve()) if args.chromium else None
        )
        try:
            for width in (1280, 960, 768, 390, 320):
                page = browser.new_page(
                    viewport={"width": width, "height": 900}, offline=True
                )
                inspect(page, width, args.report.resolve())
                page.close()
        finally:
            browser.close()


if __name__ == "__main__":
    main()
