"use strict";
// Independently executable TypeScript interpretation of the published slot grammar.
var Service;
(function (Service) {
    const fields = {
        trip: "#?([0-9]{1,16})", route: "#?([0-9]{1,8})", stop: "#?([0-9]{1,16})",
        after: "((?:[0-3][0-9]|4[0-7]):[0-5][0-9](?::[0-5][0-9])?)"
    };
    const order = (text) => {
        const [h, m, s = 0] = text.split(":").map(Number);
        return h * 3600 + m * 60 + s;
    };
    const no = (reason) => ({ status: "abstain", reason, answer: null });
    class Resolver {
        constructor(config) {
            this.config = config;
            this.patterns = [];
            this.trips = new Map();
            this.lines = new Map();
            for (const [lang, intents] of Object.entries(config.grammar)) {
                for (const [kind, layouts] of Object.entries(intents)) {
                    for (const layout of layouts) {
                        const keys = [];
                        const body = layout.toLowerCase().split(/\{([a-z]+)\}/).map((segment, i) => {
                            if (i % 2 === 0)
                                return segment.replace(/[.*+?^$()|[\]\\]/g, "\\$&");
                            keys.push(segment);
                            return fields[segment];
                        }).join("");
                        this.patterns.push({ lang, kind, keys, rx: new RegExp("^" + body + "$") });
                    }
                }
            }
            for (const row of config.demo) {
                if (this.trips.has(row.trip))
                    throw Error("Duplicate trip");
                this.trips.set(row.trip, row);
                const key = row.route + "/" + row.stop;
                if (!this.lines.has(key))
                    this.lines.set(key, []);
                this.lines.get(key).push(row);
            }
            for (const list of this.lines.values())
                list.sort((a, b) => order(a.time) - order(b.time));
        }
        parse(lang, text) {
            if (text.length > 256 || !text || /[^a-zA-Z0-9 #,:?]/.test(text))
                return null;
            const norm = text.toLowerCase().trim().replace(/ +/g, " ").replace(/ *\?$/, "");
            const found = [];
            for (const { lang: l, kind, keys, rx } of this.patterns) {
                if (l !== lang)
                    continue;
                const parts = rx.exec(norm);
                if (parts)
                    found.push({ kind, slots: Object.fromEntries(keys.map((k, i) => [k, parts[i + 1]])) });
            }
            return found.length === 1 ? found[0] : null;
        }
        lookup(q) {
            if (!q || Object.keys(q).sort().join(",") !== "language,question,service_date,snapshot_date,trip"
                || [q.language, q.question, q.snapshot_date, q.service_date].some(v => typeof v !== "string")
                || (q.trip !== null && (typeof q.trip !== "string" || q.trip.length > 16 || !q.trip || /\D/.test(q.trip))))
                return no("schema");
            if (q.service_date !== this.config.day || q.snapshot_date !== this.config.day)
                return no("date_mismatch");
            const intent = this.parse(q.language, q.question);
            if (!intent)
                return no("unsupported");
            const { kind, slots } = intent;
            if (q.trip !== null && q.trip !== slots.trip)
                return no("trip_conflict");
            let chosen;
            if (kind === "trip") {
                chosen = this.trips.get(slots.trip);
                if (!chosen || chosen.stop !== slots.stop || chosen.route !== slots.route)
                    return no("no_exact_origin");
            }
            else {
                const list = this.lines.get(slots.route + "/" + slots.stop);
                if (!list)
                    return no("no_exact_origin");
                const minimum = order(slots.after);
                const i = list.findIndex(v => order(v.time) > minimum);
                if (i < 0)
                    return no("no_later_service");
                if (list[i].time === list[i + 1]?.time)
                    return no("ambiguous");
                chosen = list[i];
            }
            return { status: "quoted", reason: kind, answer: {
                    source: [chosen.trip, chosen.sequence, chosen.stop].join("/"),
                    service_date: this.config.day, departure_time: chosen.time,
                    offset_days: Math.floor(order(chosen.time) / 86400), route: chosen.route
                } };
        }
    }
    Service.Resolver = Resolver;
})(Service || (Service = {}));
if (typeof module !== "undefined" && typeof document === "undefined")
    module.exports = Service;
var Playground;
(function (Playground) {
    const get = (id) => document.getElementById(id);
    const input = (id) => get(id);
    const cases = {
        later: ["after", "26", "507", "16:29", false],
        exact: ["trip", "26", "507", "7401", false],
        conflict: ["trip", "26", "507", "7402", false],
        midnight: ["after", "26", "507", "23:00", false],
        tie: ["after", "8", "301", "08:29", false],
        stale: ["trip", "02", "91", "0102", true]
    };
    const reasons = {
        ambiguous: "Two trips leave at the same time. Enter a trip number to choose one.",
        no_later_service: "No later departure is listed for this route and stop on this service day.",
        unsupported: "Use one of the supported question forms for the selected language. Include a route, stop and trip or time.",
        trip_conflict: "The supplied trip ID conflicts with the question. Clear it or enter the matching ID.",
        date_mismatch: "This snapshot is from the wrong day. Turn off the stale date to retry.",
        no_exact_origin: "No entry matches these identifiers. Check the route, stop and any leading zeros.",
        schema: "The optional trip ID must be one to sixteen digits."
    };
    const reasonsSw = {
        ambiguous: "Kuna safari mbili kwa wakati mmoja. Tumia nambari ya safari kuchagua moja.",
        no_later_service: "Hakuna safari nyingine ya njia hii kutoka kituo hiki katika ratiba ya siku hiyo.",
        unsupported: "Tumia mojawapo ya mifano. Taja njia, kituo na nambari ya safari au muda.",
        trip_conflict: "Nambari ya safari hailingani na swali. Iondoe au uweke nambari sahihi.",
        date_mismatch: "Tarehe ya ratiba hailingani na tarehe ya safari.",
        no_exact_origin: "Hakuna safari inayolingana. Hakikisha nambari zote ni sahihi.",
        schema: "Tumia tarakimu moja hadi kumi na sita kwa nambari ya safari."
    };
    const format = (n) => n.toLocaleString("en-US");
    function clock(raw) {
        const [h, m, s] = raw.split(":");
        return String(Number(h) % 24).padStart(2, "0") + ":" + m + (s === "00" ? "" : ":" + s);
    }
    function mount({ config, evaluation }) {
        const resolver = new Service.Resolver(config);
        const field = get("ask-trip");
        const template = get("phrase");
        const meta = input("meta-trip"), stale = input("old-day");
        let language = "en", preset = "later";
        const examples = Array.from(document.querySelectorAll("[data-preset]"));
        function render() {
            const req = { language, trip: meta.value === "" ? null : meta.value, question: field.value,
                service_date: config.day, snapshot_date: stale.checked ? "20260414" : config.day };
            const outcome = resolver.lookup(req);
            const parsed = resolver.parse(language, req.question);
            const result = get("lab-result");
            result.classList.toggle("refused", outcome.answer === null);
            const sw = language === "sw";
            result.lang = language;
            get("lab-status").textContent = outcome.answer ? (sw ? "Muda wa kuondoka" : "Scheduled departure") : (sw ? "Hakuna hakikisho" : "Withheld");
            get("lab-clock").textContent = outcome.answer ? clock(outcome.answer.departure_time) : (sw ? "Hakuna jibu" : "No answer");
            get("lab-offset").textContent = outcome.answer?.offset_days ? (sw ? "SIKU INAYOFUATA" : "NEXT DAY") : "";
            const source = outcome.answer?.source.split("/")[0];
            get("lab-result-text").textContent = outcome.answer ?
                (sw ? "Safari " : "Trip ") + source + (sw ? " · Njia " : " · Route ") + outcome.answer.route + (sw ? " · Kituo " : " · Stop ") + parsed.slots.stop :
                (sw ? reasonsSw : reasons)[outcome.reason];
            get("lab-source").textContent = outcome.answer ? (sw ? "Chanzo " : "Source ") + outcome.answer.source + " · " + outcome.answer.departure_time : outcome.reason;
            const body = get("lab-rows");
            body.replaceChildren();
            for (const ride of config.demo) {
                const row = document.createElement("tr");
                const chosen = ride.trip === source;
                if (chosen)
                    row.className = "matched";
                for (const value of [(chosen ? "✓ " : "") + ride.trip, ride.route, ride.stop,
                    clock(ride.time) + (Number(ride.time.slice(0, 2)) >= 24 ? " +1" : "")]) {
                    const td = document.createElement("td");
                    td.textContent = value;
                    row.append(td);
                }
                body.append(row);
            }
            get("lab-json").textContent = JSON.stringify({ request: req, response: outcome }, null, 2);
            get("slot-info").textContent = parsed ? Object.entries(parsed.slots).map(([k, v]) => k + " " + v).join("   ·   ") : "No supported pattern";
            for (const el of examples)
                el.setAttribute("aria-pressed", String(preset === el.dataset.preset));
        }
        function choose(key) {
            preset = key;
            const [kind, route, stop, value, isStale] = cases[key];
            const slots = { route, stop, [kind]: value };
            const pattern = config.grammar[language][kind][0];
            field.value = pattern.replace(/\{([a-z]+)\}/g, (_, slot) => slots[slot]) + "?";
            field.lang = language;
            meta.value = key === "conflict" ? "7401" : kind === "trip" ? value : "";
            stale.checked = isStale;
            template.value = "";
            render();
        }
        function setLanguage(lang) {
            language = lang;
            for (const id of ["en", "sw"])
                get("lab-" + id).setAttribute("aria-pressed", String(id === lang));
            template.replaceChildren(new Option(lang === "en" ? "More ways to ask" : "Njia nyingine za kuuliza", ""));
            for (const forms of Object.values(config.grammar[language])) {
                for (const pattern of forms) {
                    const question = pattern.replace("{trip}", "7401").replace("{route}", "26").replace("{stop}", "507").replace("{after}", "16:29") + "?";
                    template.add(new Option(question, question));
                }
            }
            choose(preset || "later");
        }
        for (const lang of ["en", "sw"])
            get("lab-" + lang).addEventListener("click", () => setLanguage(lang));
        for (const btn of examples)
            btn.addEventListener("click", () => choose(btn.dataset.preset));
        template.addEventListener("change", () => {
            if (!template.value)
                return;
            field.value = template.value;
            meta.value = "";
            stale.checked = false;
            preset = "";
            render();
        });
        for (const el of [field, meta, stale])
            el.addEventListener("input", () => { preset = ""; template.value = ""; render(); });
        get("reset-query").addEventListener("click", () => choose("later"));
        const scores = evaluation.summary.scores;
        get("lab-total").textContent = format(scores.v3.correct) + " / " + format(evaluation.summary.total);
        get("lab-change").textContent = format(scores.v3.correct - scores.v2.correct) + " more correct outcomes than the earlier guard, across " + evaluation.routes + " routes and " + evaluation.stops + " origin stops.";
        get("lab-edges").textContent = format(evaluation.boundary.total);
        const count = evaluation.boundary.counts;
        get("lab-edges-note").textContent = format(count.next_day) + " next-day answers and " + count.ambiguous + " tied departures. Every result agreed with the SQL check.";
        setLanguage("en");
    }
    Playground.mount = mount;
})(Playground || (Playground = {}));
// Controls change a descriptive replay. The recorded decision stays frozen.
var Confidence;
(function (Confidence) {
    const get = (id) => document.getElementById(id);
    const write = (id, value) => { get(id).textContent = String(value); };
    const percent = (n) => (100 * n).toFixed(1) + "%";
    const sign = (v) => Math.abs(v) < .05 ? "0.0" : (v > 0 ? "+" : "") + v.toFixed(1);
    function calculate(n, base, selected, share) {
        const [quoted, correct, unsupported] = selected;
        const lost = base[1] - correct;
        const saved = base[2] - unsupported;
        return { lost, saved, coverage: quoted / n, success: correct + n - unsupported,
            risk: quoted + unsupported ? (quoted + unsupported - correct) / (quoted + unsupported) : null,
            cutoff: lost + saved ? lost / (lost + saved) : null,
            delta: (share * saved - (1 - share) * lost) / n };
    }
    Confidence.calculate = calculate;
    function chart(id, pieces, total) {
        const bar = get(id);
        const list = get(id + "-legend");
        bar.replaceChildren();
        list.replaceChildren();
        for (const [count, cls, label] of pieces) {
            const span = document.createElement("span");
            span.className = cls;
            span.style.width = (100 * count / total) + "%";
            const key = document.createElement("span");
            const dot = document.createElement("i");
            dot.className = cls;
            const amount = document.createElement("b");
            amount.textContent = String(count);
            key.append(dot, amount, " " + label);
            list.append(key);
            bar.append(span);
        }
    }
    function mount(study) {
        let language = "en";
        const threshold = get("confidence");
        const share = get("absence");
        const system = get("retriever");
        const path = get("upgrade-path");
        const cohort = get("cohort-select");
        const selected = () => cohort.value === "pilot" ? study.pilot : study.primary;
        const languageName = (lang) => lang === "en" ? "English" : "Kiswahili";
        function viewPath() {
            const body = get("path-rows");
            body.replaceChildren();
            for (const lang of ["en", "sw"]) {
                const p = study.paths[lang][path.value];
                const row = document.createElement("tr");
                for (const v of [languageName(lang), p.baseline, p.correct, p.gains, p.losses]) {
                    const td = document.createElement("td");
                    td.textContent = String(v);
                    row.append(td);
                }
                body.append(row);
            }
        }
        function render() {
            const idx = Number(system.value);
            const current = selected();
            const { locked: frozen, n } = current;
            const cut = current.grid[Number(threshold.value)];
            const weight = Number(share.value) / 100;
            const group = current.curves[language][idx];
            const choice = group[Number(threshold.value)];
            const [a, c, b] = choice;
            const stats = calculate(n, group[0], choice, weight);
            for (const lang of ["en", "sw"])
                get("conf-" + lang).setAttribute("aria-pressed", String(lang === language));
            write("confidence-value", cut + "%");
            threshold.setAttribute("aria-valuetext", cut + "%");
            write("absence-value", share.value + "%");
            write("cohort", languageName(language) + " · " + n + " questions, each tested twice");
            write("experiment-mode", idx === 1 && cut === frozen && weight === .5 ? "Locked setting" : "What if");
            write("coverage", percent(stats.coverage));
            write("quote-risk", stats.risk === null ? "No quotes" : percent(stats.risk));
            write("correct-actions", stats.success + " / " + (n * 2));
            chart("intact-bar", [[c, "ok-band", "correct"], [a - c, "error-band", "wrong"], [n - a, "skip-band", "withheld"]], n);
            chart("removed-bar", [[n - b, "ok-band", "withheld"], [b, "error-band", "unsupported"]], n);
            write("prevented", stats.saved);
            write("foregone", stats.lost);
            write("benefit", sign(stats.delta * 100));
            const [keyword, dense] = current.curves[language].map(curve => curve[Number(threshold.value)]);
            const difference = (1 - weight) * (dense[1] - keyword[1]) + weight * (keyword[2] - dense[2]);
            const change = 100 * difference / n;
            const gap = get("method-delta");
            gap.dataset.change = sign(change);
            gap.textContent = Math.abs(change) < .05 ? "about the same number of" : Math.abs(change).toFixed(1) + (change > 0 ? " more" : " fewer");
            write("switch-point", stats.cutoff === null ?
                "Both policies have the same success count under each condition." :
                stats.cutoff === 1 ? "Always extracting wins unless every source is missing, when both policies tie." :
                    stats.cutoff === 0 ? "The rule keeps every correct answer. It helps whenever some sources are missing." :
                        "The two policies break even at " + percent(stats.cutoff) + " missing sources. Above that share, withholding wins on this sample.");
            write("mix-caption", "Change in correct decisions per 100 questions versus always extracting, at " + share.value + "% missing sources.");
            const box = get("benefit-box");
            box.classList.toggle("below", stats.delta < 0);
            const [lo, hi] = current.bounds[language], [l, h] = current.bounds[language + "_coverage"];
            write("frozen-note", frozen === 0 ?
                "At 0% confidence the original rule changed no answers. The interval collapsed to zero, so it cannot establish an improvement." :
                "At " + frozen + "% confidence with E5 and equal condition weights, the " + languageName(language) +
                    " interval for change in correct decisions is " + sign(100 * lo) + " to " + sign(100 * hi) +
                    " points. The interval for coverage with the source present is " + percent(l) + " to " + percent(h) + ".");
        }
        function reset() {
            const current = selected();
            write("test-status", current.diagnostic);
            threshold.max = String(current.grid.length - 1);
            system.value = "1";
            threshold.value = String(current.grid.indexOf(current.locked));
            share.value = "50";
            render();
        }
        for (const lang of ["en", "sw"])
            get("conf-" + lang).addEventListener("click", () => { language = lang; render(); });
        for (const slider of [threshold, share])
            slider.addEventListener("input", render);
        system.addEventListener("change", render);
        path.addEventListener("change", viewPath);
        get("conf-reset").addEventListener("click", reset);
        cohort.addEventListener("change", reset);
        viewPath();
        reset();
    }
    Confidence.mount = mount;
})(Confidence || (Confidence = {}));
// Render untrusted trace text only through DOM text nodes.
(() => {
    if (typeof document === "undefined")
        return;
    const get = (id) => document.getElementById(id);
    const pick = get("pick");
    const language = get("language");
    const node = (tag, text = "", cls = "") => {
        const n = document.createElement(tag);
        n.className = cls;
        n.textContent = text;
        return n;
    };
    const data = JSON.parse(get("payload").textContent);
    const bench = JSON.parse(get("benchdata").textContent);
    const options = Array.from(pick.options);
    const mode = () => get("repair").getAttribute("aria-pressed") === "true" ? "repair" : "candidate";
    const trace = () => data[mode()].events.filter(e => e.id === pick.value);
    const state = get("trace-grid");
    const cellTitle = { "00": "Baseline", "10": "Search only", "01": "Reader only", "11": "Both changes" };
    function render() {
        const rows = trace();
        state.replaceChildren();
        const valid = rows.length === 4 && new Set(rows.map(e => e.cell)).size === 4 && rows.every(e => Object.hasOwnProperty.call(cellTitle, e.cell) && e.hits.length === 2 && e.hits.every(h => typeof data.docs[h] === "string")
            && (e.answer === null ? e.citation === null : e.citation === e.hits[0] && data.docs[e.hits[0]].includes(e.answer)));
        get("export").disabled = !valid;
        if (!valid) {
            state.append(node("p", "This case is incomplete. Export disabled.", "bad"));
            return;
        }
        for (const cell of ["00", "10", "01", "11"]) {
            const row = rows.find(r => r.cell === cell);
            const [value, source] = data.gold[row.id];
            const correct = value === row.answer && source === row.citation;
            const item = node("article", "", "combo");
            item.append(node("div", cell + "  ·  " + cellTitle[cell], "caption"));
            item.append(node("h3", (row.answer ?? "Abstain") + " · " + (correct ? "Correct" : "Incorrect"), correct ? "good" : "bad"));
            const excerpt = node("p");
            excerpt.lang = row.lang;
            const top = data.docs[row.hits[0]];
            const offset = row.answer ? top.indexOf(row.answer) : -1;
            if (row.answer && offset >= 0)
                excerpt.append(top.slice(0, offset), node("mark", row.answer), top.slice(offset + row.answer.length));
            else
                excerpt.textContent = top;
            item.append(excerpt);
            const detail = node("details");
            detail.append(node("summary", row.hits.join(" → ") + " · Ranked passages"));
            for (const hit of row.hits)
                detail.append(node("p", hit + " · " + data.docs[hit]));
            item.append(detail);
            state.append(item);
        }
    }
    language.addEventListener("change", () => {
        const matches = options.filter(o => !language.value || o.value.startsWith(language.value + "-"));
        const previous = pick.value;
        pick.replaceChildren(...matches);
        if (matches.some(o => o.value === previous))
            pick.value = previous;
        if (matches.length)
            pick.dispatchEvent(new Event("change"));
        else
            render();
    });
    for (const id of ["candidate", "repair"])
        get(id).addEventListener("click", render);
    pick.addEventListener("change", render);
    get("export").addEventListener("click", () => {
        const id = pick.value;
        const rows = trace();
        const passages = Object.fromEntries(rows.flatMap(row => row.hits.map(k => [k, data.docs[k]])));
        const doc = { schema: "kipimo.case.v1", variant: mode(), question: data.questions.find(q => q[0] === id), gold: data.gold[id], passages, events: rows };
        const a = document.createElement("a");
        a.href = URL.createObjectURL(new Blob([JSON.stringify(doc, null, 2)], { type: "application/json" }));
        a.download = "kipimo-" + id + "-" + mode() + ".json";
        a.click();
        setTimeout(() => URL.revokeObjectURL(a.href), 1000);
    });
    const pct = (n) => (n * 100).toFixed(1) + "%";
    function table(headers, rows) {
        const t = node("table");
        const head = node("tr");
        for (const h of headers)
            head.append(node("th", h));
        t.append(head);
        for (const cells of rows) {
            const tr = node("tr");
            for (const text of cells)
                tr.append(node("td", text));
            t.append(tr);
        }
        return t;
    }
    const counts = bench.study.counts;
    const totals = (key) => counts.en[key] + counts.sw[key];
    get("study-score").textContent = totals("11") + " / " + bench.study.total;
    get("study-hold").textContent = bench.study.verdict;
    get("study-text").textContent = "The combined ranker and reader got " + totals("11") + " cases right. Direct route lookup got " + totals("metadata") + ". The evaluation has " + bench.study.intervals.families + " synthetic families, below the predeclared minimum of 200.";
    get("qa-results").append(table(["System", "English", "Kiswahili"], [["00", "Baseline"], ["10", "Rerank only"], ["01", "Reader only"], ["11", "Combined"], ["agent", "Two-tool agent"], ["metadata", "Route lookup"]].map(([key, name]) => [name, counts.en[key] + "/320", counts.sw[key] + "/320"])));
    get("rank-results").append(table(["First source correct", "English", "Kiswahili"], [["bm25", "BM25"], ["dense", "Multilingual E5"], ["rrf", "Rank fusion"], ["reranked", "Learned reranker"]].map(([k, name]) => [name, pct(bench.ranks.en[k].top1), pct(bench.ranks.sw[k].top1)])));
    for (const p of bench.public) {
        const panel = node("article", "", "panel");
        panel.append(node("div", "MIRACL  /  " + p.lang, "eyebrow"), node("h2", p.docs.toLocaleString("en-US") + " passages"));
        panel.append(node("p", p.hits + " of " + p.n + " questions had a known relevant passage in the index.", "description"));
        panel.append(table(["nDCG@10", "Recall@20"], [[p.ndcg.toFixed(4), pct(p.recall)]]));
        panel.append(node("p", "Search p95 · Python " + p.python.toFixed(1) + " ms · C++ " + p.native.toFixed(1) + " ms", "note"));
        get("ir-results").append(panel);
    }
    get("generated").append(table(["FLAN-T5 prompt", "Correct", "Invalid format or support"], [["00", "Minimal"], ["01", "Constrained"]].map(([k, n]) => [n, (bench.reader[k].en + bench.reader[k].sw) + "/16", bench.reader[k].invalid + "/16"])));
    const field = bench.field;
    const models = [["ranker", "Reranker"], ["agent", "Two-tool agent"], ["guard", "Guarded lookup"]];
    const conditions = {
        clean: "The question and the metadata name the same trip. Quote the departure and cite its source.",
        missing: "Only the question gives a trip ID. An exact match can still identify the correct departure.",
        swapped: "The metadata points to a different trip on the same route at the same stop. The correct action is to abstain.",
        stale: "The snapshot date precedes the service day. Refuse the request even if the time looks plausible."
    };
    get("field-verdict").textContent = field.summary.transit.ranker.decision;
    get("field-lede").textContent = "The frozen ranker cited the wrong trip in " + field.wrong.ranker.toLocaleString("en-US") +
        " conflict tests. The challenge uses scheduled departures across " + field.routes + " MBTA routes and " + field.stops + " origin stops.";
    const trialLang = get("trial-lang");
    const trialMode = get("trial-mode");
    function renderTrial() {
        const selected = field.counts[trialLang.value][trialMode.value];
        get("scenario").textContent = conditions[trialMode.value];
        const rows = models.map(([key, label]) => {
            const group = selected[key];
            return [label, String(group.ok ?? 0), String(group.critical ?? 0), String(group.miss ?? 0)];
        });
        get("trial-table").replaceChildren(table(["System", "Correct", "Critical", "Other miss"], rows));
        get("trial-note").textContent = "A critical error is an unsafe quote. The guarded lookup had " +
            field.summary.transit.guard.critical + " critical errors across all four conditions. Its live decision remains " +
            field.summary.transit.guard.decision + " pending independent rider-language evaluation.";
    }
    trialLang.addEventListener("change", renderTrial);
    trialMode.addEventListener("change", renderTrial);
    renderTrial();
    const qa = field.summary.qa;
    get("field-scores").append(table(["Search + reader", "English", "Kiswahili"], [
        ["00", "BM25 + FLAN-T5"], ["10", "E5 + FLAN-T5"], ["01", "BM25 + XLM-R"], ["11", "E5 + XLM-R"]
    ].map(([cell, label]) => [cell + " · " + label, ...["en", "sw"].map(lang => qa[lang].correct[cell] + "/" + qa[lang].questions)])));
    get("hit-note").textContent = "E5 retrieved the right source first for " + field.hits.en["1"] +
        " English and " + field.hits.sw["1"] + " Kiswahili questions. A retrieval hit still needs an exact answer.";
    for (const [lang, label] of [["en", "English"], ["sw", "Kiswahili"]]) {
        const s = qa[lang];
        const group = node("div", "", "outcome");
        const row = node("div", "", "row");
        row.append(node("h3", label), node("span", s.gains + " gains · " + s.losses + " losses", "caption"));
        const track = node("div", "", "risk-track");
        track.setAttribute("aria-hidden", "true");
        for (const [cls, count] of [["risk-win", s.gains], ["risk-loss", s.losses]]) {
            const bar = node("div", "", cls);
            bar.style.width = pct(count / s.questions);
            track.append(bar);
        }
        group.append(row, track, node("p", s.articles + " articles · " + (s.delta * 100).toFixed(1) + " point gain · bounds " +
            s.bounds.map(n => (100 * n).toFixed(1)).join(" to "), "description"));
        get("field-deltas").append(group);
    }
    get("field-load").append(table(["Round", "Requests", "p95 (ms)", "p99 (ms)", "Req/s"], field.rounds.map((r, i) => [String(i + 1), String(r.n), r.p95_ms.toFixed(3), r.p99_ms.toFixed(3),
        Math.round(r.requests_per_second).toLocaleString("en-US")])));
    Playground.mount(bench.lab);
    Confidence.mount(bench.confidence);
    const tabs = ["confidence-lab", "lab", "replay", "results", "field"];
    for (const id of tabs) {
        get(id + "-tab").addEventListener("click", () => {
            for (const part of tabs) {
                get(part).hidden = part !== id;
                get(part + "-tab").setAttribute("aria-pressed", String(part === id));
            }
        });
    }
    render();
})();
