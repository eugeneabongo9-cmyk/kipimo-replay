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
// Only numeric IDs, aggregate evidence and categorical outcomes enter the shared report.
var Translation;
(function (Translation) {
    const cells = ["00", "10", "01", "11"];
    const names = { "00": "Kiswahili only", "10": "Search only", "01": "Reader only", "11": "Both stages" };
    const outcomes = { Y: "Correct answer", S: "Wrong span", D: "Wrong source", N: "No passage", "?": "Reference absent" };
    const filters = ["loss", "gain", "kept", "miss", "all"];
    const captions = { loss: "Lost", gain: "Gained", kept: "Kept correct", miss: "Both missed", all: "All" };
    const signed = (n) => (n > 0 ? "+" : "") + n;
    const points = (n) => (n * 100).toFixed(1);
    function node(tag, text = "", cls = "") {
        const el = document.createElement(tag);
        el.textContent = text;
        el.className = cls;
        return el;
    }
    function subset(row, engine, arm) {
        const word = row[engine];
        return arm === "mt" ? word.slice(0, 4) : word[0] + word.slice(4);
    }
    function mount(study) {
        const get = (id) => document.getElementById("tr-" + id);
        const put = (id, value) => { get(id).textContent = String(value); };
        const arm = get("arm");
        const scope = get("scope");
        const pick = get("id");
        let engine = "e5", cell = "01", filter = "loss";
        let selected = [];
        const path = () => arm.value;
        const group = () => study.summary[scope.value][engine][path()];
        const word = (row) => subset(row, engine, path());
        const category = (row) => {
            const v = word(row);
            const right = v[cells.indexOf(cell)] === "Y";
            return v[0] === "Y" ? (right ? "kept" : "loss") : (right ? "gain" : "miss");
        };
        const outcomesInView = () => study.rows.filter(r => scope.value === "all" || r.label !== "absent");
        const engineName = () => engine === "e5" ? "E5" : "BM25";
        const verdict = () => cell === "00" ? "Control" : path() === "human" ? "Reference" : group().cells[cell].losses ? "Block" : "Hold";
        const report = (r) => ({
            id: r.id, family: r.group, reference: r.label, change: category(r),
            results: Object.fromEntries(cells.map((key, i) => [key, outcomes[word(r)[i]]]))
        });
        // These inputs exist exclusively in the opt-in local report. JS strings are UTF-16,
        // so slice Unicode code points to use the same offsets as Python and SQLite.
        function showPrivate(r) {
            if (!study.local)
                return;
            const panel = get("private"), entry = study.local.cases[r.id];
            const english = path() === "mt" ? 1 : 2;
            const j = cell[1] === "1" ? english : 0;
            const src = entry.ranked[engine][cell[0] === "1" ? english : 0];
            const q = node("p", entry.forms[0], "q");
            q.lang = "sw";
            panel.append(q, node("p", (english === 1 ? "Machine" : "Human") + " wording · " + (entry.forms[english] || "Empty")), node("p", "English reference · " + entry.reference));
            if (!src)
                return;
            const span = entry.spans.find(([reader, key]) => reader === j && key === src);
            const text = Array.from(study.local.docs[src]);
            const quote = node("blockquote");
            if (span) {
                const [, , a, b] = span;
                quote.append(text.slice(0, a).join(""), node("mark", text.slice(a, b).join("")), text.slice(b).join(""));
            }
            else
                quote.textContent = text.join("");
            panel.append(node("p", names[cell] + " · " + src.slice(0, 12) + (src === entry.source ? " · designated passage" : " · different passage"), "mono"), quote);
        }
        function showCase() {
            const parent = get("details");
            parent.replaceChildren();
            get("private").replaceChildren();
            const idx = pick.selectedIndex;
            const r = selected[idx];
            pick.disabled = !r;
            get("prev").disabled = idx <= 0;
            get("next").disabled = !r || idx === selected.length - 1;
            put("info", r ? (idx + 1) + " of " + selected.length + " · Family " + r.group : "No matching cases");
            if (!r) {
                parent.append(node("p", "This selection has no cases. Choose another filter.", "note"));
                return;
            }
            const v = word(r), grid = node("div", "", "tr-cards");
            cells.forEach((c, i) => {
                const card = node("div", "", (c === cell ? "is-active " : "") + (v[i] === "Y" ? "pass" : ""));
                card.append(node("span", c + " · " + names[c], "caption"), node("b", outcomes[v[i]], v[i] === "Y" ? "good" : ""));
                grid.append(card);
            });
            const why = r.label === "absent" ? "The reference text is missing from the designated passage. This row cannot demonstrate reader quality." :
                v[0] === "Y" && v[3] !== "Y" ? (v[2] === "Y" && v[1] === "Y" ? "Both isolated changes preserved this answer. The combination lost it." :
                    v[2] === "Y" ? "Restoring Kiswahili search recovers this answer while keeping the English reader question." :
                        v[1] === "Y" ? "Restoring the Kiswahili reader question recovers this answer while keeping English search." :
                            "Only the original path answered correctly. Restoring either stage alone was insufficient.") :
                    "The search selects a passage. The reader must quote the exact reference from that passage.";
            parent.append(grid, node("p", why + (r.label === "moved" ? " The supplied offset was inaccurate. The reference occurs elsewhere in the passage." : "")));
            showPrivate(r);
        }
        const buttons = [];
        filters.forEach(f => {
            const b = document.createElement("button");
            b.onclick = () => { filter = f; setList(); };
            buttons.push(b);
            get("groups").append(b);
        });
        function setList() {
            const rows = outcomesInView();
            filters.forEach((f, i) => {
                const count = f === "all" ? rows.length : rows.filter(r => category(r) === f).length;
                buttons[i].textContent = captions[f] + " · " + count;
                buttons[i].setAttribute("aria-pressed", String(f === filter));
            });
            const previous = pick.value;
            selected = rows.filter(r => filter === "all" || category(r) === filter);
            pick.replaceChildren(...selected.map(r => new Option("Case " + r.id, String(r.id))));
            if (selected.some(r => String(r.id) === previous))
                pick.value = previous;
            showCase();
        }
        const controls = cells.map(key => {
            const b = document.createElement("button");
            b.id = "tr-path-" + key;
            b.onclick = () => { cell = key; filter = key === "00" ? "all" : "loss"; render(); };
            get("options").append(b);
            return b;
        });
        function render() {
            const block = group(), base = block.cells["00"], target = block.cells[cell];
            const original = cell === "00", human = path() === "human", n = block.n;
            for (const method of ["e5", "bm25"]) {
                get(method).setAttribute("aria-pressed", String(method === engine));
            }
            put("denom", n + " questions");
            cells.forEach((c, i) => {
                const row = controls[i], s = block.cells[c];
                const bars = node("div", "", "tr-bars");
                bars.setAttribute("aria-hidden", "true");
                for (const amount of [s.correct, s.source_hits - s.correct]) {
                    const fill = node("i");
                    fill.style.width = 100 * amount / n + "%";
                    bars.append(fill);
                }
                row.replaceChildren(node("span", names[c]), bars, node("b", String(s.correct)));
                row.setAttribute("aria-pressed", String(cell === c));
                row.setAttribute("aria-label", names[c] + ", " + s.correct + " correct answers, " + s.source_hits + " correct sources out of " + n);
            });
            put("pick", names[cell] + " · " + engineName());
            put("verdict", verdict());
            get("verdict").classList.toggle("neutral", verdict() !== "Block");
            put("base", base.correct);
            put("answer", target.correct);
            put("gain", target.gains);
            put("loss", target.losses);
            put("net", signed(target.correct - base.correct));
            const compared = cell === "01" ? "11" : "01";
            const diff = target.correct - block.cells[compared].correct;
            const contrast = diff ? Math.abs(diff) + (diff > 0 ? " more" : " fewer") + " correct answers than " : "the same number of correct answers as ";
            put("reason", original ? "The original question goes to both stages. " + engineName() + " found the designated passage " + base.source_hits + " times. Only " + base.correct + " answers matched the reference." :
                "Search found the right passage " + target.source_hits + " times. This path gave " + contrast + (compared === "11" ? "using English at both stages." : "using English only for the reader."));
            put("caveat", original ? "This is the comparison baseline. Live approval remains on hold." : human ?
                "AfriQA supplied these translations. They show what the wording changes, without testing a translator." :
                target.losses ? "The replacement rule blocks a change that loses even one previously correct answer." : "No observed losses. Live approval still requires independent evidence.");
            const int = study.summary.intervals["01-11"];
            put("inference", engine === "e5" && !human && scope.value === "all" ?
                "With E5, translating only for the reader beat translating both stages by " + points(int.delta) +
                    " percentage points across " + study.summary.families + " equally weighted families. Adjusted interval " + int.bounds.map(points).join(" to ") +
                    " points from 10,000 paired resamples." : "This comparison is descriptive. The uncertainty estimates apply to E5 with machine translation on the full set.");
            const absent = study.rows.filter(r => r.label === "absent").length;
            put("limit", (scope.value === "all" ? absent + " references cannot be extracted from the designated passage. They remain in the denominator." : absent + " references missing from their passages are excluded here.") +
                " Earlier TyDi studies share " + study.overlap.question_lang + " normalized Kiswahili questions with this study. Live use remains on hold.");
            const e = block.effects;
            put("math", "Change in correct answers relative to Kiswahili only · Search " + signed(e.search) + " · Reader " + signed(e.reader) +
                " · Interaction " + signed(e.interaction) + " · Combined " + signed(e.total) + ".");
            put("policy", study.local ? "Local view · Highlighting shows the selected path’s quoted span. Exports exclude source text." :
                "Verify a download with python3 -m research.afriqa_review FILE.json. The full cohort determines the verdict even if you export only gains.");
            setList();
        }
        get("e5").onclick = () => { engine = "e5"; render(); };
        get("bm25").onclick = () => { engine = "bm25"; render(); };
        arm.onchange = scope.onchange = render;
        pick.onchange = showCase;
        get("next").onclick = () => { pick.selectedIndex++; showCase(); };
        get("prev").onclick = () => { pick.selectedIndex--; showCase(); };
        get("reset").onclick = () => {
            engine = "e5";
            cell = "01";
            arm.value = "mt";
            scope.value = "all";
            filter = "loss";
            pick.replaceChildren();
            render();
        };
        get("export").onclick = () => {
            const review = { schema: "kipimo.afriqa.review.v1", events_sha256: study.events_sha256,
                engine, wording: path(), scope: scope.value, cell, change: names[cell], comparison: verdict(),
                production: "HOLD", cohort: group(), filter, selected_cases: selected.map(report) };
            const link = document.createElement("a");
            link.href = URL.createObjectURL(new Blob([JSON.stringify(review, null, 2)], { type: "application/json" }));
            link.download = ["afriqa", engine, path(), cell, scope.value, filter].join("-") + ".json";
            link.click();
            setTimeout(() => URL.revokeObjectURL(link.href), 1000);
        };
        render();
    }
    Translation.mount = mount;
})(Translation || (Translation = {}));
// All four variants see the same retrieved source. UI filters only change the review queue.
var ReaderLab;
(function (ReaderLab) {
    const cells = ["00", "10", "01", "11"];
    const names = { "00": "OPUS", "10": "NLLB", "01": "OPUS + Kiswahili", "11": "NLLB + Kiswahili", sw: "Kiswahili only" };
    const kinds = ["gain", "loss", "kept", "miss"];
    const labels = { gain: "Gained", loss: "Lost", kept: "Kept", miss: "Both missed", prior: "Four earlier losses", all: "All" };
    const outcomes = { Y: "Correct answer", D: "Wrong source", "?": "Reference absent", S: "Wrong span", F: "Text format differs", L: "Longer span", P: "Partial answer", X: "Different text" };
    const status = (r, key) => key === "sw" ? r.original : r.cells[cells.indexOf(key)];
    const prior = (r) => r.original === "Y" && r.cells[0] !== "Y";
    const signed = (x) => (x > 0 ? "+" : "") + x;
    const pp = (x) => (x > 0 ? "+" : "") + (100 * x).toFixed(1);
    function el(tag, copy = "", cls = "") {
        const n = document.createElement(tag);
        n.textContent = copy;
        n.className = cls;
        return n;
    }
    function mount(study) {
        const get = (id) => document.getElementById("rd-" + id);
        const put = (id, value) => { get(id).textContent = String(value); };
        const base = get("base");
        const pick = get("id");
        let target = "10", focus = "loss", selected = [];
        const from = () => base.value;
        const score = (key) => study.rows.filter(r => status(r, key) === "Y").length;
        const kind = (r) => status(r, from()) === "Y" ?
            (status(r, target) === "Y" ? "kept" : "loss") : (status(r, target) === "Y" ? "gain" : "miss");
        const subset = (key) => study.rows.filter(r => key === "all" || (key === "prior" ? prior(r) : kind(r) === key));
        function cohort() {
            const before = score(from()), after = score(target), gains = subset("gain").length, losses = subset("loss").length;
            return { before, after, gains, losses, delta: after - before, decision: losses ? "BLOCK" : "HOLD" };
        }
        function detail(r) {
            const area = get("private");
            area.replaceChildren();
            if (!study.local) {
                area.append(el("p", "This shared report omits source text. Run make reader-study with the pinned models for translations and highlighted passages.", "help"));
                return;
            }
            const item = study.local.cases[r.id], source = study.local.docs[item.src], span = item.spans[cells.indexOf(target)];
            const question = el("p", item.sw, "q");
            question.lang = "sw";
            area.append(question, el("p", "OPUS · " + (item.opus || "Empty")), el("p", "NLLB · " + (item.nllb || "Empty")), el("p", "Reference · " + item.ref));
            const quote = el("blockquote");
            if (span) {
                // Python records Unicode code points. String.slice would index UTF-16 code units.
                const chars = Array.from(source);
                quote.append(chars.slice(0, span[0]).join(""), el("mark", chars.slice(span[0], span[1]).join("")), chars.slice(span[1]).join(""));
            }
            else
                quote.textContent = "No span returned.";
            area.append(quote);
        }
        function show() {
            const index = pick.selectedIndex, r = selected[index], area = get("case");
            area.replaceChildren();
            get("private").replaceChildren();
            get("prev").disabled = index <= 0;
            get("next").disabled = index < 0 || index === selected.length - 1;
            if (!r) {
                put("index", "No matching questions");
                area.append(el("p", "Choose another outcome or change the reader input.", "note"));
                return;
            }
            put("index", (index + 1) + " of " + selected.length + " · Family " + r.group);
            const cards = el("div", "", "rd-cards");
            for (const key of ["sw", ...cells]) {
                const code = key === "sw" ? r.original : r.shape[cells.indexOf(key)], box = el("div", "", (code === "Y" ? "hit " : "") + (key === target ? "chosen" : ""));
                box.append(el("span", names[key]), el("b", outcomes[code]));
                cards.append(box);
            }
            const fixes = cells.filter(c => status(r, c) === "Y").map(c => names[c]);
            let why = kind(r) === "loss" ? "The same passage supported a correct answer before the change. The selected input lost it." :
                kind(r) === "gain" ? "The reader recovered the exact answer from the same passage." :
                    kind(r) === "kept" ? "Both reader inputs returned the exact answer." : "Neither reader input returned the exact answer.";
            if (r.original === "D")
                why = "Search missed the designated passage. A reader change alone cannot fix this source error.";
            if (r.label === "absent")
                why = r.original === "D" ? why + " The reference is also missing from that passage." : "The designated passage does not contain the supplied reference. The exact score cannot assess this answer fairly.";
            if (prior(r))
                why = "The original Kiswahili reader answered correctly. OPUS lost this answer. " +
                    (fixes.length ? "Recovered by " + fixes.join(" and ") + "." : "None of the four translated inputs recovered it.");
            const form = r.shape[cells.indexOf(target)];
            if (form === "L")
                why += " The predicted span contains the reference plus extra words or numbers. It still fails exact scoring.";
            if (form === "P")
                why += " The prediction contains only part of the reference.";
            if (form === "F")
                why += " The words match after normalization. The original text differs.";
            area.append(cards, el("p", why));
            detail(r);
        }
        function queue(filter, keep = false) {
            const current = pick.value;
            focus = filter;
            selected = subset(focus);
            for (const button of get("filters").querySelectorAll("button")) {
                const k = button.dataset.kind;
                button.textContent = labels[k] + (k === "prior" ? "" : " · " + subset(k).length);
                button.setAttribute("aria-pressed", String(k === focus));
            }
            pick.replaceChildren(...selected.map(r => new Option("Case " + r.id, String(r.id))));
            pick.disabled = selected.length === 0;
            if (keep && selected.some(r => String(r.id) === current))
                pick.value = current;
            show();
        }
        function refresh() {
            const c = cohort(), start = from();
            for (const key of cells) {
                const b = get("path-" + key);
                b.setAttribute("aria-pressed", String(key === target));
                b.querySelector("em").style.left = 100 * c.before / study.rows.length + "%";
            }
            put("pair", names[start] + " → " + names[target]);
            put("decision", start === target ? "Control" : c.decision);
            get("decision").classList.toggle("neutral", !c.losses);
            put("before", c.before);
            put("after", c.after);
            put("net", signed(c.delta) + " net");
            const map = get("units"), legend = get("key");
            map.replaceChildren();
            legend.replaceChildren();
            for (const key of kinds) {
                const items = subset(key);
                map.append(...items.map(() => el("i", "", "rd-" + key)));
                const button = el("button", labels[key] + " " + items.length, "rd-" + key);
                button.addEventListener("click", () => {
                    queue(key);
                    const active = get("filters").querySelector('[aria-pressed="true"]');
                    active.focus();
                });
                legend.append(button);
            }
            const recovered = study.summary.recovered[target].length;
            const lost = subset("loss").map(r => r.shape[cells.indexOf(target)]);
            const reasons = [["L", "longer"], ["P", "partial"], ["F", "format"], ["X", "different text"]].map(([key, label]) => {
                const n = lost.filter(s => s === key).length;
                return n ? n + " " + label : "";
            }).filter(Boolean);
            put("triage", reasons.length ? "Lost spans · " + reasons.join("  /  ") : "No exact answers lost in this comparison");
            put("story", (start === target ? "The inputs match." : c.losses ? "A single loss blocks replacement." : "No losses here. Live approval still needs fresh evidence.") +
                " " + names[target] + " recovered " + recovered + " of the four earlier losses.");
            const uncertainty = study.summary.intervals[target];
            put("bounds", start === "00" && uncertainty ?
                "Family average " + pp(uncertainty.delta) + " percentage points. Adjusted interval " + uncertainty.bounds.map(pp).join(" to ") + ". One square per question." :
                "One square per question. The 295 cases were reviewed previously and cannot confirm a release.");
            queue(focus, true);
        }
        for (const key of cells) {
            const button = el("button", names[key]), track = el("span", "", "rd-track"), fill = el("i");
            button.id = "rd-path-" + key;
            fill.style.width = 100 * score(key) / study.rows.length + "%";
            track.append(fill, el("em"));
            track.setAttribute("aria-hidden", "true");
            button.append(track, el("b", String(score(key))));
            button.addEventListener("click", () => { target = key; refresh(); });
            get("paths").append(button);
        }
        for (const key of ["loss", "gain", "kept", "miss", "all", "prior"]) {
            const button = el("button");
            button.dataset.kind = key;
            button.addEventListener("click", () => queue(key));
            get("filters").append(button);
        }
        const dev = study.summary.dev;
        function metric(title, values, denom) {
            const block = el("div");
            block.append(el("h3", title));
            for (const key of ["opus", "nllb"]) {
                const row = el("div", "", "rd-metric"), track = el("span"), bar = el("i");
                bar.style.width = 100 * values[key] / (denom ?? 100) + "%";
                track.append(bar);
                row.append(el("div", key.toUpperCase()), track, el("b", denom ? values[key] + " / " + denom : values[key].toFixed(2)));
                block.append(row);
            }
            get("metrics").append(block);
        }
        metric("Translation overlap · chrF++", dev.chrf);
        metric("Capitalized words and digits kept", dev.anchors, dev.anchors.eligible);
        metric("Question word matched", dev.question_word, dev.question_word.eligible);
        const e = study.summary.effects;
        put("method", "In the separate answer replay, switching the translator changed the total by " + signed(e.translator) +
            ". Adding Kiswahili to OPUS changed it by " + signed(e.append) + ". The interaction was " + signed(e.interaction) +
            ", giving a combined change of " + signed(e.total) + ". Intervals compare each variant with OPUS across 277 families using 10,000 paired resamples and a correction for three comparisons. All 30 missing references stay in the denominator.");
        base.addEventListener("change", refresh);
        pick.addEventListener("change", show);
        for (const [id, step] of [["prev", -1], ["next", 1]]) {
            get(id).addEventListener("click", () => { pick.selectedIndex += step; show(); });
        }
        get("reset").addEventListener("click", () => { base.value = "00"; target = "10"; focus = "loss"; pick.value = ""; refresh(); });
        get("export").addEventListener("click", () => {
            const packet = { schema: "kipimo.reader.v1", events_sha256: study.events_sha256, base: from(), target, filter: focus,
                production: "HOLD", cohort: cohort(), cases: selected };
            const url = URL.createObjectURL(new Blob([JSON.stringify(packet, null, 2)], { type: "application/json" }));
            const link = el("a");
            link.href = url;
            link.download = "reader-" + from() + "-" + target + "-" + focus + ".json";
            link.click();
            setTimeout(() => URL.revokeObjectURL(url), 2000);
        });
        refresh();
    }
    ReaderLab.mount = mount;
})(ReaderLab || (ReaderLab = {}));
// Ranking is label-free. Outcomes enter only after a queue is in order.
var Priority;
(function (Priority) {
    const modes = ["drop", "old", "new"];
    const names = { search: ["BM25", "E5"], reader: ["OPUS", "NLLB"] };
    const labels = { drop: "Margin drop", old: "Original margin", new: "New margin" };
    const rules = {
        drop: "Start where the gap between the top two answer scores shrank most.",
        old: "Start where the old reader preferred its top answer by the widest margin.",
        new: "Start where the new reader’s two best answers scored closest together."
    };
    const reasons = { Y: "Exact answer", D: "Wrong passage", S: "Wrong span", "?": "Reference absent" };
    const lost = (r) => r.result[0] === "Y" && r.result[1] !== "Y";
    function rank(signals, mode) {
        const key = (r) => mode === "drop" ? r.new - r.old : mode === "old" ? -r.old : r.new;
        return signals.filter(r => r.change !== "same").sort((a, b) => key(a) - key(b) || a.id - b.id).map(r => r.id);
    }
    Priority.rank = rank;
    function el(tag, s = "", cls = "") {
        const n = document.createElement(tag);
        n.textContent = s;
        n.className = cls;
        return n;
    }
    function svg(tag, attrs, s = "") {
        const n = document.createElementNS("http://www.w3.org/2000/svg", tag);
        for (const [k, v] of Object.entries(attrs))
            n.setAttribute(k, String(v));
        if (s)
            n.textContent = s;
        return n;
    }
    function graph(area, band, points, budget, mode) {
        const w = area.clientWidth, h = area.clientHeight;
        if (!w || !h)
            return;
        const n = points.length - 1, total = points[n];
        const x = (i) => 26 + (w - 41) * i / n;
        const y = (v) => 18 + (h - 60) * (1 - v / total);
        const chart = svg("svg", { viewBox: "0 0 " + w + " " + h, "aria-hidden": "true" });
        const label = (a, b, s, anchor = "middle") => svg("text", { x: a, y: b, "text-anchor": anchor, "font-size": 12, fill: "#52696c" }, s);
        const line = (a, b, c, d, stroke, dash = "") => svg("line", { x1: a, y1: b, x2: c, y2: d, stroke, "stroke-dasharray": dash || "none" });
        const ticks = total > 8 ? [0, 3, 6, 9, total] : [0, 2, 4, total];
        for (const v of ticks)
            chart.append(line(x(0), y(v), x(n), y(v), "#e1eae7"), label(x(0) - 8, y(v) + 4, String(v), "end"));
        for (const i of [0, Math.round(n / 4), Math.round(n / 2), Math.round(n * 3 / 4), n]) {
            chart.append(label(x(i), h - 24, String(i)));
        }
        chart.append(label((w + 12) / 2, h - 5, "Changes reviewed"));
        const top = band.map((v, i) => x(i) + "," + y(v[1])), bottom = band.map((v, i) => x(i) + "," + y(v[0]));
        chart.append(svg("polygon", { points: [...top, ...bottom.reverse()].join(" "), fill: "#dce8ea", opacity: .9 }));
        chart.append(line(x(0), y(0), x(n), y(total), "#617d84", "5 4"));
        // Exact staircase. Each vertical move is one observed lost answer.
        let path = "M" + x(0) + " " + y(0);
        for (let i = 1; i <= n; i++)
            if (points[i] !== points[i - 1])
                path += " H" + x(i) + " V" + y(points[i]);
        chart.append(svg("path", { d: path + " H" + x(n), stroke: "#007356", "stroke-width": 2.6, fill: "none", "stroke-linejoin": "round" }));
        chart.append(line(x(budget), y(0), x(budget), y(total), "#1e4e4e", "3 3"));
        chart.append(svg("circle", { cx: x(budget), cy: y(points[budget]), r: 5.5, fill: "#007356", stroke: "#fff", "stroke-width": 2 }));
        area.replaceChildren(chart);
        area.setAttribute("aria-label", labels[mode] + ". Reviewing " + budget + " of " + n + " changes finds " + points[budget] + " of " + total + " losses.");
    }
    function mount(study, archiveIds) {
        const get = (id) => document.getElementById("pq-" + id);
        const put = (id, s) => { get(id).textContent = String(s); };
        const press = (button, b) => button.setAttribute("aria-pressed", String(b));
        const slider = get("count"), pick = get("case");
        const budget = () => Number(slider.value);
        const preset = (pct) => Math.ceil(pct * Number(slider.max) / 100);
        let name = "search", mode = "drop";
        let part, queues, curves;
        const caseId = (r) => name === "reader" ? archiveIds[r.id] : r.id;
        const info = () => part.summary;
        const selected = () => queues[mode][pick.selectedIndex];
        const inside = (index) => index < budget();
        const sum = (k) => curves[k][budget()];
        function draw() { graph(get("graph"), part.band, curves[mode], budget(), mode); }
        function local(r) {
            const root = get("local");
            root.replaceChildren();
            if (!study.local)
                return;
            const d = study.local[name], item = d.cases[r.id], q = el("h3", item.q);
            q.lang = name === "reader" ? "sw" : "en";
            root.append(q, el("p", "Reference · " + item.answers.join(" / ")));
            item.arms.forEach((arm, j) => {
                const [lo, hi] = arm.span, text = Array.from(d.docs[arm.source]);
                const box = el("blockquote");
                box.append(el("b", names[name][j] + " · "), text.slice(0, lo).join(""), el("mark", text.slice(lo, hi).join("")), text.slice(hi).join(""));
                root.append(box);
            });
        }
        function annotate() {
            const idx = pick.selectedIndex, r = selected();
            for (const button of get("loss-list").querySelectorAll("button")) {
                const pos = Number(button.dataset.pos);
                const state = inside(pos);
                button.classList.toggle("in", state);
                press(button, pos === idx);
                button.textContent = (state ? "✓ " : "× ") + (pos + 1);
                button.title = "Case " + caseId(queues[mode][pos]) + " · " + (state ? "In queue" : "Outside budget");
                button.setAttribute("aria-label", "Position " + (pos + 1) + ", " + button.title);
            }
            const status = get("status");
            const desc = lost(r) ? "Lost" : r.result[1] === "Y" ? "Gained" : "Both missed";
            status.textContent = desc + " · " + (inside(idx) ? "In queue" : "Outside budget");
            status.className = "badge " + (lost(r) ? "bad" : r.result[1] === "Y" ? "good" : "");
        }
        const positionButtons = modes.map(k => {
            const btn = el("button", labels[k]);
            btn.append(el("b"));
            btn.addEventListener("click", () => changeOrder(k));
            return btn;
        });
        get("ranking").append(el("span", "Case position by order"), ...positionButtons);
        function show() {
            annotate();
            const idx = pick.selectedIndex, r = selected(), panel = get("comparison");
            get("prev").disabled = idx === 0;
            get("next").disabled = idx === queues[mode].length - 1;
            panel.replaceChildren();
            positionButtons.forEach((btn, j) => {
                const k = modes[j], pos = queues[k].indexOf(r) + 1;
                press(btn, k === mode);
                btn.querySelector("b").textContent = "#" + pos;
            });
            for (const [j, arm] of names[name].entries()) {
                const card = el("div", "", "pq-response"), margin = el("em", "Margin");
                margin.append(el("strong", ((j ? r.new : r.old) / 1e6).toFixed(3)));
                card.append(el("span", arm), el("b", reasons[r.result[j]], r.result[j] === "Y" ? "good" : ""), margin);
                panel.append(card);
            }
            const why = r.change === "source" ? "The passage changed even though the answer text stayed the same." :
                name === "search" ? "Both the cited passage and the answer changed." : "The reader chose a different span from the same passage.";
            put("explain", why + " Queue ID " + r.id + ".");
            get("open-reader").hidden = name !== "reader";
            local(r);
        }
        function adjust() {
            const b = budget(), s = info(), found = sum(mode), missed = s.losses - found, range = part.band[b];
            put("used", b);
            put("total", "of " + s.changed + " changes");
            slider.setAttribute("aria-valuetext", b + " of " + s.changed + " changes");
            for (const btn of get("budgets").querySelectorAll("button"))
                press(btn, preset(Number(btn.dataset.share)) === b);
            for (const k of modes) {
                const btn = get(k);
                press(btn, k === mode);
                btn.querySelector("b").textContent = sum(k) + " / " + s.losses;
            }
            put("rule", rules[mode]);
            put("line", labels[mode]);
            put("description", "With " + b + " reviews, this order finds " + found + " of " + s.losses + " losses. Random review averages " + (b * s.losses / s.changed).toFixed(2) + " at this budget, with a 95% range of " + range[0] + " to " + range[1] + ".");
            put("outcome", (missed ? missed + " of " + s.losses + " losses " + (missed === 1 ? "falls" : "fall") + " outside the queue." : "Every known loss is in this queue.") + " Select a position to inspect it. ✓ Included · × Outside budget.");
            get("export").disabled = b === 0;
            draw();
            annotate();
        }
        function changeOrder(k, keep = true) {
            const id = keep ? selected()?.id : undefined;
            mode = k;
            const q = queues[k], list = get("loss-list");
            list.replaceChildren();
            pick.replaceChildren(...q.map((r, i) => new Option("#" + (i + 1) + " · Case " + caseId(r), String(r.id))));
            for (const [pos, r] of q.entries())
                if (lost(r)) {
                    const btn = el("button");
                    btn.dataset.pos = String(pos);
                    btn.addEventListener("click", () => { pick.selectedIndex = pos; show(); });
                    list.append(btn);
                }
            pick.selectedIndex = id === undefined ? q.findIndex(lost) : q.findIndex(r => r.id === id);
            show();
            adjust();
        }
        function choose(k) {
            name = k;
            part = study.cohorts[k];
            const s = info(), [before, after] = names[k];
            queues = {};
            curves = {};
            const signals = part.rows.map(({ id, old, new: next, change }) => ({ id, old, new: next, change }));
            for (const m of modes) {
                const q = rank(signals, m).map(i => part.rows[i]);
                queues[m] = q;
                const values = [0];
                for (const r of q)
                    values.push(values[values.length - 1] + Number(lost(r)));
                curves[m] = values;
            }
            slider.max = String(s.changed);
            slider.value = String(preset(10));
            press(get("search"), k === "search");
            press(get("reader"), k === "reader");
            put("source", k === "search" ? "TyDi QA   /   1,000 English questions   /   Search change" : "AfriQA   /   295 Kiswahili questions   /   Reader change");
            put("lead", "Switching from " + before + " to " + after + " raised correct answers from " + s.correct[0] + " to " + s.correct[1] + ". The new system gained " + s.gains + " answers and lost " + s.losses + " the old system got right.");
            put("context", k === "search" ? "The search engine changed. The same reader extracted both answers." : "The translator changed. The reader used the same English passage.");
            put("decision", s.decision === "BLOCK" ? "Update blocked" : "On hold");
            put("limit", k === "search" ? "This English study used 1,000 previously unused public training questions, one per screened article, and a fixed pool of their passages. The screen can miss paraphrases." : "This is a retrospective reader comparison. Thirty references were absent from their designated passages. Case numbers retain the original AfriQA IDs. Queue IDs follow file order.");
            changeOrder("drop", false);
        }
        get("reader").addEventListener("click", () => choose("reader"));
        get("search").addEventListener("click", () => choose("search"));
        get("reset").addEventListener("click", () => choose(name));
        slider.addEventListener("input", adjust);
        get("graph").addEventListener("click", e => {
            const rect = get("graph").getBoundingClientRect();
            slider.value = String(Math.round((e.clientX - rect.left - 26) / (rect.width - 41) * info().changed));
            adjust();
        });
        new ResizeObserver(draw).observe(get("graph"));
        for (const btn of get("budgets").querySelectorAll("button")) {
            btn.addEventListener("click", () => { slider.value = String(preset(Number(btn.dataset.share))); adjust(); });
        }
        for (const k of modes)
            get(k).addEventListener("click", () => changeOrder(k));
        pick.addEventListener("change", show);
        for (const [id, step] of [["prev", -1], ["next", 1]])
            get(id).addEventListener("click", () => { pick.selectedIndex += step; show(); });
        get("open-reader").addEventListener("click", () => {
            const id = String(caseId(selected()));
            document.getElementById("reader-tab").click();
            document.getElementById("rd-reset").click();
            document.querySelector('#rd-filters [data-kind="all"]').click();
            const select = document.getElementById("rd-id");
            select.value = id;
            select.dispatchEvent(new Event("change"));
            select.focus();
            select.scrollIntoView({ block: "center" });
        });
        get("export").addEventListener("click", () => {
            const data = { schema: "kipimo.queue.v1", queues_sha256: study.queues_sha256, cohort: name, mode, budget: budget(), ids: queues[mode].slice(0, budget()).map(r => r.id) };
            const url = URL.createObjectURL(new Blob([JSON.stringify(data, null, 2)], { type: "application/json" }));
            const link = el("a");
            link.href = url;
            link.download = "queue-" + name + "-" + mode + "-" + budget() + ".json";
            link.click();
            setTimeout(() => URL.revokeObjectURL(url), 2000);
        });
        choose("search");
    }
    Priority.mount = mount;
})(Priority || (Priority = {}));
// Use integer ratios for the one-sided clean-sample boundary, including exact ties.
var Planner;
(function (Planner) {
    function excludes(size, n, losses) {
        if (size - n < losses)
            return true;
        const steps = Math.min(n, losses), gap = Math.max(n, losses);
        let numerator = 20n, denominator = 1n;
        for (let i = 0; i < steps; i++) {
            numerator *= BigInt(size - gap - i);
            denominator *= BigInt(size - i);
            if (numerator <= denominator)
                return true;
        }
        return false;
    }
    function minimum(size, limit) {
        let lo = 0, hi = size;
        while (lo < hi) {
            const n = Math.floor((lo + hi) / 2);
            if (excludes(size, n, limit + 1))
                hi = n;
            else
                lo = n + 1;
        }
        return lo;
    }
    Planner.minimum = minimum;
    function bound(size, draws) {
        let lo = 0, hi = size - draws;
        while (lo < hi) {
            const mid = Math.ceil((lo + hi) / 2);
            if (excludes(size, draws, mid))
                hi = mid - 1;
            else
                lo = mid;
        }
        return lo;
    }
    Planner.bound = bound;
    const num = (n) => n.toLocaleString("en-US");
    const count = (n, word) => num(n) + " " + word + (n === 1 ? "" : "s");
    const loss = (n) => num(n) + (n === 1 ? " loss" : " losses");
    function chance(size, n, errors) {
        if (errors === 0 || n === 0)
            return "0%";
        if (size - n < errors)
            return "100%";
        let miss = 1;
        for (let i = 0; i < errors; i++)
            miss *= (size - n - i) / (size - i);
        const pct = 100 * (1 - miss);
        if (pct >= 99.95)
            return ">99.9%";
        if (pct < 0.05)
            return "<0.1%";
        return pct.toFixed(1) + "%";
    }
    function mount(study) {
        const get = (id) => document.getElementById("ra-" + id);
        const input = (id) => get(id);
        const btn = (id) => get(id);
        const put = (id, value) => get(id).textContent = value;
        const slider = input("draws"), order = get("order");
        const limits = [...get("limits").querySelectorAll("button")];
        const options = ["reader", "search", "custom"];
        let source = "reader", limit = 4;
        let packet = "", filename = "";
        function example(name, ids, k, n) {
            const group = study.cohorts[name];
            const lost = (id) => /^Y[^Y]/.test(group.rows[id].result);
            const prefix = ids.slice(0, k).filter(lost).length;
            const found = ids.slice(k, k + n).filter(lost).length;
            const tail = ids.length - k, left = group.summary.losses - prefix;
            put("context", name === "search" ? "Historical replay · English search" : "Historical replay · Kiswahili reader");
            put("opening", "The first " + k + " ranked checks found " + prefix + " of " + group.summary.losses + " lost answers. That left " + left + " among " + tail + " changes.");
            put("follow", "Next " + n + " in ranked order");
            put("observed", loss(found) + " found");
            put("after", loss(left - found) + " still outside the review.");
            put("uniform", count(n, "random check") + " instead");
            put("chance", chance(tail, n, left) + " chance");
            put("expect", "Chance of finding at least one more loss. Expected count " + (n * left / tail).toFixed(2) + " given the known outcomes.");
            put("block", "Update blocked · All " + group.summary.losses + " known losses count toward the release decision.");
        }
        function draw(fit) {
            const isOwn = source === "custom";
            const part = source === "custom" ? null : study.cohorts[source];
            const size = part ? part.summary.changed : input("size").valueAsNumber;
            const k = part ? Math.ceil(size / 10) : input("target").valueAsNumber;
            get("values").hidden = !isOwn;
            get("replay").hidden = isOwn;
            put("source", isOwn ? "Custom · One group" : source === "reader" ? "AfriQA · Reader" : "TyDi QA · Search");
            for (const name of options)
                btn(name).setAttribute("aria-pressed", String(name === source));
            for (const b of limits)
                b.setAttribute("aria-pressed", String(Number(b.textContent) === limit));
            const bad = ![size, k].every(Number.isInteger) || size < 1 || size > 10000 || k < 0 || k > size;
            get("calc").hidden = bad;
            get("error").hidden = !bad;
            slider.disabled = bad || k === size;
            btn("match").disabled = bad;
            btn("export").disabled = bad;
            get("steps").hidden = bad;
            if (bad) {
                packet = "";
                put("error", "Enter 1 to 10,000 changed cases. Priority cases must be a whole number from zero to the batch size.");
                for (const key of ["value", "needed", "time", "explain"])
                    put(key, "");
                return;
            }
            const rest = size - k, needed = minimum(rest, limit);
            slider.max = String(rest);
            if (fit)
                slider.value = String(needed);
            const n = Number(slider.value), unseen = bound(rest, n), total = k + n;
            put("value", num(n));
            btn("match").disabled = n === needed;
            put("needed", "Minimum for this limit · " + num(needed));
            put("number", num(total));
            put("unit", "of " + num(size) + " changes to review");
            put("k", num(k));
            put("n", num(n));
            put("left", num(rest - n));
            get("first").style.width = 100 * k / size + "%";
            get("part").style.width = 100 * n / size + "%";
            put("condition", rest === n ? "Every change will be checked." : n === 0 ? "No random evidence about the remainder." : "If the random sample contains no losses");
            put("result", "95% upper bound · " + loss(unseen));
            put("note", n < needed ? "Above your limit. Plan " + count(needed - n, "more random check") + " before you start." :
                "This meets your limit of " + loss(limit) + " outside the review. Any observed loss still blocks the update.");
            const minutes = input("minutes");
            const duration = total * minutes.valueAsNumber;
            put("time", !minutes.value || !minutes.validity.valid ? "Use 1–120 minutes" :
                (duration >= 60 ? num(Math.floor(duration / 60)) + " h " : "") + (duration % 60 || !duration ? (duration % 60) + " min" : "") + " total");
            // Build the export from unlabelled signals alone.
            const ids = part ? Priority.rank(part.rows.map(({ id, old, new: next, change }) => ({ id, old, new: next, change })), order.value) :
                Array.from({ length: size }, (_, i) => i + 1);
            if (source !== "custom")
                example(source, ids, k, n);
            const group = source === "reader" ? "sw" : source === "search" ? "en" : "example";
            const batch = "demo-" + source;
            filename = "kipimo-" + source + ".json";
            packet = JSON.stringify({ batch, groups: [{ name: group, targeted: k, random: n, limit, ids }] }, null, 2);
            btn("export").disabled = total === 0;
            put("explain", total === 0 ? "Choose at least one review to export a batch." : isOwn ?
                "The export uses placeholder IDs from 1 to " + num(size) + ". Replace them with your priority order. Keep customer conversations in your existing review system." :
                "This file contains the ranked queue IDs and your planned counts. It excludes answer text and labels. Use My batch for your own review.");
            put("command", "python3 -m kipimo.review plan build/" + filename + " build/check");
            put("verify", "python3 -m kipimo.review verify build/" + filename + " build/check/plan.json JUDGMENTS.json --pin PIN");
        }
        function choose(next) {
            source = next;
            draw(true);
        }
        for (const name of options)
            btn(name).onclick = () => choose(name);
        for (const b of limits)
            b.onclick = () => { limit = Number(b.textContent); draw(true); };
        for (const key of ["size", "target"])
            input(key).oninput = () => draw(true);
        slider.oninput = () => draw(false);
        order.onchange = () => draw(false);
        input("minutes").oninput = () => draw(false);
        btn("match").onclick = () => draw(true);
        btn("reset").onclick = () => {
            input("size").value = "500";
            input("target").value = "50";
            input("minutes").value = "2";
            limit = 4;
            order.value = "drop";
            draw(true);
        };
        btn("explore").onclick = () => {
            const jump = (id) => document.getElementById(id);
            jump("priority-tab").click();
            jump("pq-" + source).click();
            jump("pq-" + order.value).click();
            const range = jump("pq-count");
            range.value = String(Math.ceil(Number(range.max) / 10) + Number(slider.value));
            range.dispatchEvent(new Event("input"));
            range.focus();
            jump("pq-title").scrollIntoView({ block: "start" });
        };
        btn("export").onclick = () => {
            if (!packet)
                return;
            const a = document.createElement("a");
            a.href = URL.createObjectURL(new Blob([packet], { type: "application/json" }));
            a.download = filename;
            a.click();
            setTimeout(() => URL.revokeObjectURL(a.href), 1200);
            get("steps").open = true;
        };
        draw(true);
    }
    Planner.mount = mount;
})(Planner || (Planner = {}));
if (typeof module !== "undefined" && typeof document === "undefined")
    Object.assign(module.exports, { Planner });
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
    Translation.mount(bench.translation);
    ReaderLab.mount(bench.readerStudy);
    Priority.mount(bench.priority, bench.readerStudy.rows.map(r => r.id));
    Planner.mount(bench.priority);
    const tabs = ["planner", "priority", "reader", "translation", "confidence-lab", "lab", "replay", "results", "field"];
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
