"""Optional offline browser check. Requires Playwright and an installed Chromium."""

import argparse
import json
import tempfile
from pathlib import Path

from kipimo.compare import compare
from research.afriqa_review import confirm
from research.assets import ROOT


def require(ok, message):
    if not ok:
        raise ValueError(message)


def check_translation(page, get, text, width_check, local):
    sample = json.loads((ROOT / "evidence/afriqa.json").read_text())
    require(get("translation").is_visible(), "Missing translation study")
    require(
        text("tr-answer") == "40" and text("tr-loss") == "4",
        "Wrong translation comparison",
    )
    width_check()
    get("tr-next").focus()
    page.keyboard.press("Enter")
    require(get("tr-id").input_value() == "82", "Keyboard review")
    get("tr-prev").click()
    require(get("tr-id").input_value() == "9", "Review order")
    if local:
        require(get("tr-private").locator("mark").count() == 1, "Missing local span")
        expected = json.loads((ROOT / "build/afriqa/events.json").read_text())
        row = next(item for item in expected if item["id"] == 9)
        src = row["ranked"]["e5"][0]
        _, _, a, b = next(x for x in row["spans"] if x[:2] == [1, src])
        from research.afriqa_run import inputs
        from research.field_qa import digest

        body = next(r["context"] for r in inputs() if digest(r["context"]) == src)
        require(
            get("tr-private").locator("mark").text_content() == body[a:b],
            "Wrong highlighted text",
        )
    else:
        require(
            not text("tr-private")
            and not page.evaluate(
                "'local' in JSON.parse(document.getElementById('benchdata').textContent).translation"
            ),
            "Raw data in public report",
        )
    with page.expect_download() as download:
        get("tr-export").click()
    with tempfile.TemporaryDirectory() as d:
        path = Path(d) / "review.json"
        download.value.save_as(path)
        review = json.loads(path.read_text())
        require(
            review["events_sha256"] == sample["events_sha256"]
            and review["production"] == "HOLD"
            and review["comparison"] == "Block"
            and review["filter"] == "loss"
            and [r["id"] for r in review["selected_cases"]] == [9, 82, 137, 275],
            "Wrong review export",
        )
        require(
            all(
                set(r) == {"id", "family", "reference", "change", "results"}
                for r in review["selected_cases"]
            ),
            "Unexpected raw fields",
        )
    require(confirm(sample, review) == ("BLOCK", 4), "Incorrect exported gate")
    for method in ("e5", "bm25"):
        get("tr-" + method).click()
        for mode, positions in [("mt", [0, 1, 2, 3]), ("human", [0, 4, 5, 6])]:
            get("tr-arm").select_option(mode)
            for cohort in ("all", "extractable"):
                get("tr-scope").select_option(cohort)
                rows = [
                    r[method]
                    for r in sample["rows"]
                    if cohort == "all" or r["label"] != "absent"
                ]
                for pos, cell in zip(positions, ("00", "10", "01", "11"), strict=True):
                    get("tr-path-" + cell).click()
                    counts = [
                        sum(r[pos] == "Y" for r in rows),
                        sum(r[0] != "Y" and r[pos] == "Y" for r in rows),
                        sum(r[0] == "Y" and r[pos] != "Y" for r in rows),
                    ]
                    require(
                        [int(text("tr-" + k)) for k in ("answer", "gain", "loss")]
                        == counts,
                        "Translation browser count differs from compact rows",
                    )
                    require(
                        get("tr-denom").text_content() == f"{len(rows)} questions",
                        "Wrong translation denominator",
                    )
                    require(
                        get("tr-verdict").text_content()
                        == (
                            "Control"
                            if cell == "00"
                            else "Reference"
                            if mode == "human"
                            else "Block"
                        ),
                        "Reference used as deployment evidence",
                    )
                    width_check()
    get("tr-path-00").click()
    get("tr-groups").locator("button").first.click()
    require(
        get("tr-id").is_disabled() and "no cases" in text("tr-details"),
        "Empty case state",
    )
    get("tr-reset").click()
    require(get("tr-id").input_value() == "9", "Reset translation study")
    get("tr-path-11").click()
    get("tr-id").select_option("69")
    require("Restoring Kiswahili search" in text("tr-details"), "Wrong repair")
    get("confidence-lab-tab").click()


def check_priority(page, get, text, width_check, local):
    from research import priority

    src = json.loads(priority.SNAPSHOT.read_text())
    require(
        get("priority").is_visible() and text("pq-used") == "27",
        "Missing default queue",
    )
    require(get("pq-graph").locator("svg").count() == 1, "Missing plot")
    require(
        "1.34" in text("pq-description") and "4 of 13" in text("pq-description"),
        "Random mean or losses",
    )
    require(
        page.evaluate(
            "'local' in JSON.parse(document.getElementById('benchdata').textContent).priority"
        )
        == local,
        "Wrong privacy boundary",
    )
    if local:
        require(
            get("pq-local").locator("mark").count() == 2, "Missing private span pair"
        )
    else:
        require(not text("pq-local"), "Public case text")
    get("pq-loss-list").locator("button").last.click()
    require(
        get("pq-case").input_value() == "445" and "#204" in text("pq-ranking"),
        "Wrong final English loss",
    )
    get("pq-ranking").locator("button").nth(1).click()
    require(
        get("pq-case").input_value() == "445"
        and get("pq-case").evaluate("s=>s.selectedIndex") == 59,
        "Lost case on rerank",
    )
    get("pq-count").focus()
    page.keyboard.press("Home")
    require(get("pq-export").is_disabled() and text("pq-used") == "0", "Empty queue")
    page.keyboard.press("End")
    require(
        text("pq-used") == "261" and "Every known loss" in text("pq-outcome"),
        "Full review",
    )
    for name, part in src["cohorts"].items():
        get("pq-" + name).click()
        summary = part["summary"]
        for pct, expected in summary["budgets"].items():
            get("pq-budgets").locator('[data-share="' + pct + '"]').click()
            require(int(text("pq-used")) == expected["review"], "Wrong budget rounding")
            for mode in priority.MODES:
                get("pq-" + mode).click()
                captured = expected[mode]["found"]
                require(
                    get("pq-" + mode).locator("b").inner_text()
                    == f"{captured} / {summary['losses']}",
                    "Mismatch in plotted captures",
                )
                require(
                    get("pq-loss-list").locator("button.in").count() == captured,
                    "Bad case flags",
                )
                require(
                    get("pq-" + mode).get_attribute("aria-pressed") == "true",
                    "Wrong selected ranker",
                )
                require(
                    get("pq-case")
                    .locator("option")
                    .evaluate_all("(os)=>os.map(o=>Number(o.value))")
                    == priority.packet(src, name, mode, summary["changed"])["ids"],
                    "Browser order differs",
                )
                width_check()
        get("pq-reset").click()
        get("pq-loss-list").locator("button").last.click()
        require("LOST · OUTSIDE BUDGET" == text("pq-status"), "Missed case not flagged")
        get("pq-prev").click()
        get("pq-next").click()
        with page.expect_download() as dl:
            get("pq-export").click()
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "queue.json"
            dl.value.save_as(path)
            request = json.loads(path.read_text())
            require(
                priority.confirm(src, request) == summary,
                "Invalid queue or outcome leak",
            )
            require(
                request["budget"] == summary["budgets"]["10"]["review"],
                "Bad export budget",
            )
        if name == "reader":
            get("pq-loss-list").locator("button").first.click()
            get("pq-open-reader").click()
            require(
                get("rd-id").input_value() == "173" and "Lost" in text("rd-filters"),
                "AfriQA file ID mapping",
            )
            get("priority-tab").click()
        page.locator(".pq-method summary").click()
        width_check()
        page.locator(".pq-method summary").click()
    get("reader-tab").click()
    get("rd-reset").click()


def check_reader(page, get, text, width_check, local):
    from research import repair

    src = json.loads(repair.HISTORY.read_text())
    require(get("reader").is_visible() and text("rd-after") == "103", "Reader default")
    require(get("rd-units").locator("i").count() == 295, "Map denominator")
    require("67.25" in text("rd-metrics"), "Development comparison")
    width_check()
    get("rd-next").focus()
    page.keyboard.press("Enter")
    require(get("rd-id").input_value() == "51", "Next regression")
    get("rd-prev").click()
    require(get("rd-id").input_value() == "16", "First regression")
    get("rd-id").select_option("154")
    require("Longer span" in text("rd-case"), "Span diagnosis")
    if local:
        require(
            "1984" in get("rd-private").locator("mark").text_content(),
            "Private highlight",
        )
    else:
        require(
            not page.evaluate(
                "'local' in JSON.parse(document.getElementById('benchdata').textContent).readerStudy"
            ),
            "Raw reader data exposed",
        )
    get("rd-key").locator(".rd-gain").click()
    with page.expect_download() as export:
        get("rd-export").click()
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "review.json"
        export.value.save_as(path)
        packet = json.loads(path.read_text())
        require(
            len(packet["cases"]) == 69 and repair.confirm(src, packet)["losses"] == 6,
            "Masked regression in review",
        )
    get("rd-filters").locator('[data-kind="prior"]').click()
    get("rd-id").select_option("275")
    get("rd-path-11").click()
    require(
        get("rd-id").input_value() == "275"
        and "Recovered by NLLB + Kiswahili." in text("rd-case"),
        "Prior loss not tracked",
    )
    if local:
        require(
            get("rd-private").locator("mark").text_content().strip() == "1975",
            "Wrong local answer",
        )
    get("rd-filters").locator('[data-kind="loss"]').click()
    for base in ("00", "10", "01", "11", "sw"):
        get("rd-base").select_option(base)
        for target in repair.CELLS:
            get("rd-path-" + target).click()
            ref = repair.review(src, base, target, "loss")
            totals = ref["cohort"]
            require(
                (int(text("rd-before")), int(text("rd-after")))
                == (totals["before"], totals["after"]),
                "Wrong reader scores",
            )
            require(
                get("rd-decision").text_content()
                == ("Control" if target == base else totals["decision"]),
                "Wrong comparison decision",
            )
            require(
                get("rd-id").is_disabled() == (not totals["losses"]),
                "Wrong empty state",
            )
            require(
                get("rd-id")
                .locator("option")
                .evaluate_all("(os)=>os.map(o=>Number(o.value))")
                == [r["id"] for r in ref["cases"]],
                "Loss list mismatch",
            )
            width_check()
    get("rd-reset").click()
    require(
        get("rd-id").input_value() == "16"
        and get("rd-decision").text_content() == "BLOCK",
        "Bad reader reset",
    )
    get("translation-tab").click()


def check_planner(page, get, text, width_check):
    """Cross-check every control against fixed evidence and an exported packet."""
    from kipimo.review import ballot, digest, plan
    from research.priority import SIGNALS, order

    require(
        get("planner").is_visible() and text("ra-chance") == "91.1% chance",
        "Audit default",
    )
    cases = json.loads((ROOT / "evidence/priority.json").read_text())["cohorts"]
    data = json.loads((ROOT / "evidence/review-audit.json").read_text())["results"]
    for name, runs in data.items():
        get("ra-" + name).click()
        for mode, row in runs.items():
            get("ra-order").select_option(mode)
            for option in row["plans"]:
                get("ra-limits").get_by_role(
                    "button", name=str(option["limit"]), exact=True
                ).click()
                require(int(text("ra-value")) == option["draws"], "Planner effort")
                require(
                    int(text("ra-observed").split()[0]) == option["ranked_extra_found"],
                    "Ranked comparison",
                )
                require(
                    int(text("ra-result").split("· ")[1].split()[0])
                    == option["if_clean"],
                    "Planner bound",
                )
                width_check()
    get("ra-search").click()
    get("ra-order").select_option("new")
    get("ra-draws").fill("40")
    require(text("ra-result") == "95% upper bound · 15 losses", "English unseen bound")
    with page.expect_download() as download:
        get("ra-export").click()
    with tempfile.TemporaryDirectory() as d:
        path = Path(d) / "batch.json"
        download.value.save_as(path)
        batch = json.loads(path.read_text())
        ids = order(
            [{k: r[k] for k in SIGNALS} for r in cases["search"]["rows"]], "new"
        )
        require(
            batch
            == {
                "batch": "demo-search",
                "groups": [
                    {"name": "en", "ids": ids, "targeted": 27, "random": 40, "limit": 9}
                ],
            },
            "Ranked export mismatch",
        )
        record = plan(batch)
        require(
            len(ballot(batch, record, digest(record))["reviews"]) == 67,
            "Invalid review handoff",
        )
    width_check()
    get("ra-explore").click()
    require(
        text("pq-used") == "67"
        and get("pq-new").get_attribute("aria-pressed") == "true",
        "Queue handoff",
    )
    get("planner-tab").click()
    get("ra-custom").click()
    get("ra-size").fill("20")
    require(
        get("ra-export").is_disabled() and get("ra-error").is_visible(),
        "Invalid batch accepted",
    )
    get("ra-target").fill("0")
    get("ra-limits").get_by_role("button", name="0", exact=True).click()
    require(text("ra-value") == "19", "Boundary tie")
    get("ra-draws").focus()
    page.keyboard.press("ArrowLeft")
    require(text("ra-result") == "95% upper bound · 1 loss", "Keyboard audit")
    get("ra-match").click()
    get("ra-minutes").fill("3")
    require(text("ra-time") == "57 min total", "Time arithmetic")
    get("ra-target").fill("20")
    require(
        text("ra-left") == "0"
        and text("ra-n") == "0"
        and get("ra-draws").is_disabled(),
        "Census",
    )
    get("ra-size").fill("10000")
    width_check()
    get("ra-reset").click()
    get("ra-reader").click()
    get("priority-tab").click()
    get("pq-search").click()
    page.wait_for_selector("#pq-graph svg")
    print("PASS · 24 audit settings, custom counts, keyboard and review export")


def check_review_form(browser):
    from kipimo.review import prepare, read, score

    frame = read(ROOT / "examples/review.json")
    with tempfile.TemporaryDirectory() as d:
        path = Path(d) / "cases"
        pin = prepare(frame, path)
        record = read(path / "plan.json")
        for width in (320, 1080):
            page = browser.new_page(
                viewport={"width": width, "height": 820}, offline=True
            )
            page.goto((path / "review.html").as_uri())

            def get(name, page=page):
                return page.locator("#" + name)

            require(
                page.evaluate("document.documentElement.scrollWidth") <= width,
                "Private form width",
            )
            require(get("save").is_disabled(), "Exported incomplete ratings")
            for i in range(9):
                get("lost" if i == 8 else "kept").click()
                if i < 8:
                    get("next").click()
            get("back").click()
            get("blank").click()
            require(get("save").is_disabled(), "Unresolved case ignored")
            get("back").click()
            get("jump").click()
            require(
                get("status").inner_text() == "8 / 9", "Did not find unresolved case"
            )
            get("kept").focus()
            page.keyboard.press("Enter")
            with page.expect_download() as download:
                get("save").click()
            file = path / "download.json"
            download.value.save_as(file)
            result = score(frame, record, read(file), pin)
            require(
                result["decision"] == "BLOCK"
                and result["observed_losses"] == 1
                and result["groups"][1]["targeted_losses"]
                + result["groups"][1]["random_losses"]
                == 1,
                "Wrong loss or group on export",
            )
            page.close()
    print("PASS · synthetic private reviews and verified exports at 320 and 1080 px")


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

    check_planner(page, get, text, width_check)
    check_priority(page, get, text, width_check, report.name == "local.html")
    check_reader(page, get, text, width_check, report.name == "reader-local.html")
    check_translation(page, get, text, width_check, report.name == "private.html")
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
        "threshold settings, 24 priority comparisons, 20 reader pairs, 32 translation views, navigation, exports and keyboard",
        flush=True,
    )


def check_ballot(browser):
    """Exercise form submission on synthetic data only. No real research votes."""
    from research.reader_review import packet, parse, reconcile, render

    cases = {
        i: [
            "Kituo gani?",
            "One. <b>test</b> </script>",
            [["Which?", "One"], ["What?", "Two"]],
        ]
        for i in range(4)
    }
    with tempfile.TemporaryDirectory() as d:
        votes = []
        for slot, w in [("A", 320), ("B", 1080)]:
            payload, key = packet(cases, "e" * 32, slot)
            path = Path(d) / "form.html"
            path.write_text(render(payload), encoding="utf8")
            pg = browser.new_page(viewport={"width": w, "height": 900}, offline=True)
            pg.goto(path.as_uri())
            require(
                pg.evaluate("document.documentElement.scrollWidth") <= w, "Form width"
            )
            require(pg.locator("#save").is_disabled(), "Incomplete ballot")
            require(pg.locator("#source b").count() == 0, "Markup injection")
            for i in range(len(cases)):
                for box in pg.locator("article").all():
                    score = (
                        "supported"
                        if box.locator("blockquote").text_content() == "One"
                        else "partial"
                    )
                    box.locator("select").first.select_option("preserved")
                    box.locator("select").last.select_option(score)
                if i + 1 < len(cases):
                    pg.locator("#next").click()
            pg.locator("#prev").click()
            require(
                pg.locator("select").first.input_value() == "preserved",
                "Selection lost",
            )
            pg.locator("#next").click()
            with pg.expect_download() as dl:
                pg.locator("#save").click()
            dest = Path(d) / ("ratings-" + slot + ".json")
            dl.value.save_as(dest)
            require("Kituo" not in dest.read_text(), "Raw text in ratings")
            votes.append(parse(json.loads(dest.read_bytes()), payload, key))
            pg.close()
        require(
            not reconcile(*votes)["needs_review"]
            and all(votes[0][i, "opus"]["answer"] == "supported" for i in cases),
            "Ratings misaligned",
        )
        print("PASS · simulated forms with swapped order, 320 and 1080 px")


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
            check_ballot(browser)
            check_review_form(browser)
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
