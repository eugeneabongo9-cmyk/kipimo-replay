"""Independent hand controls for the translation study."""

import unittest

from research.afriqa_run import collect, components, generate, summarize_row
from research.field_qa import digest


def source(i=0, title="Place", context="North, east"):
    return {
        "id": str(i),
        "title": title,
        "context": context,
        "question_lang": f"wapi {i}?",
        "question_translated": f"where {i}?",
        "answer_pivot": {"text": ["east"], "answer_start": [7]},
    }


class InferenceTests(unittest.TestCase):
    def test_original_query_cannot_see_supplied_translation(self):
        observed = []
        translations = generate(
            ["wapi"], lambda q: observed.append(q) or ("where", False)
        )
        self.assertEqual(observed, ["wapi"])
        self.assertEqual(translations, [("where", False)])

    def test_connected_families_and_blank_titles(self):
        rows = [
            source(3, None, "a"),
            source(8, "B", "a"),
            source(9, "b", "x"),
            source(10, None, "q"),
        ]
        self.assertEqual(components(rows), [3, 3, 3, 10])
        self.assertEqual(components(rows[::-1]), [10, 3, 3, 3])

    def test_score_requires_correct_source_and_uses_same_context(self):
        gold = source()
        docs = {digest(t): t for t in ("North, east", "South, east")}
        a, b = docs
        calls = []

        def reader(q, text):
            calls.append((q, text))
            return [7, 11] if q == "where" or q.startswith("where ") else [0, 5]

        rec = collect(
            0,
            ["wapi", "where", "where 0?"],
            False,
            {"bm25": [a, b, a], "e5": [a, b, a]},
            docs,
            reader,
        )
        self.assertEqual(len(calls), 5)
        self.assertEqual(summarize_row(gold, rec, docs, 0)["e5"], "SDYDSYY")
        rec["spans"][0][-1] = 999
        with self.assertRaises(ValueError):
            summarize_row(gold, rec, docs, 0)


class AuditTests(unittest.TestCase):
    def test_sql_matches_with_a_unicode_span_and_detects_damage(self):
        from research.afriqa_audit import oracle

        row = source(context="Kenya, east")
        row["context"] = "Kéñyá, east"
        d = digest(row["context"])
        rec = collect(
            0,
            ["wapi", "where", "where?"],
            False,
            {"bm25": [None, d, d], "e5": [d, d, d]},
            {d: row["context"]},
            lambda *a: [7, 11],
        )
        self.assertEqual(
            oracle([row], [rec])[0],
            {"bm25": "NYNYYNY", "e5": "YYYYYYY", "label": "exact"},
        )
        rec["spans"][0][-1] = 9
        self.assertEqual(oracle([row], [rec])[0]["e5"], "SSYYSYY")
        rec["spans"].pop()
        with self.assertRaisesRegex(ValueError, "Missing span"):
            oracle([row], [rec])

    def test_sixteen_paired_outcomes(self):
        import itertools

        from research.afriqa import decision, describe

        for word in itertools.product("YS", repeat=4):
            result = describe([word])
            a, b, c, d = map(int, [x == "Y" for x in word])
            e = result["effects"]
            self.assertEqual(
                (e["search"], e["reader"], e["interaction"], e["total"]),
                (b - a, c - a, d - c - b + a, d - a),
            )
            self.assertEqual(e["reader_after_search"], d - b)
            self.assertEqual(e["search_after_reader"], d - c)
            self.assertEqual(
                decision(result["cells"], "11"), "BLOCK" if d < a else "HOLD"
            )

    def test_masked_losses_veto_replacement(self):
        from research.afriqa import decision, describe

        cells = describe(["YSSS", "SSSY", "SSSY"])["cells"]
        self.assertEqual(cells["11"]["correct"], 2)
        self.assertEqual(decision(cells, "11"), "BLOCK")

    def test_cluster_means_differ_from_raw_rates(self):
        from research.afriqa import intervals

        cases = [{"group": 0, "e5": "SSYS"}] * 3 + [{"group": 1, "e5": "YSSS"}]
        estimate = intervals(cases)
        self.assertEqual(estimate["01-00"]["delta"], 0)
        self.assertEqual(estimate["01-00"]["direction"], "inconclusive")
        self.assertEqual(estimate, intervals(cases[::-1]))


class SnapshotTests(unittest.TestCase):
    def setUp(self):
        import json

        from research.afriqa import HISTORY

        self.study = json.loads(HISTORY.read_text())
        self.rows = self.study["rows"]

    def test_duplicate_id(self):
        from research.afriqa import validate

        self.rows[0] = self.rows[1]
        with self.assertRaisesRegex(ValueError, "Duplicate"):
            validate(self.rows)

    def test_shared_passage_cannot_flip_between_readers(self):
        from research.afriqa import validate

        self.rows[0]["bm25"] = "YSDSSSS"
        with self.assertRaisesRegex(ValueError, "Unpaired reader"):
            validate(self.rows)

    def test_missing_reader(self):
        from research.afriqa import validate

        self.rows[0]["e5"] = self.rows[0]["e5"][:-1]
        with self.assertRaisesRegex(ValueError, "Malformed"):
            validate(self.rows)

    def test_reference_not_in_passage_cannot_pass(self):
        from research.afriqa import validate

        next(r for r in self.rows if r["label"] == "absent")["e5"] = "YYYYYYY"
        with self.assertRaisesRegex(ValueError, "Impossible"):
            validate(self.rows)

    def test_auditor_rejects_invented_gain(self):
        from research.afriqa import recount

        self.study["summary"]["all"]["e5"]["mt"]["cells"]["01"]["gains"] += 1
        with self.assertRaisesRegex(ValueError, "SQL recount"):
            recount(self.rows, self.study["summary"])

    def test_independent_interval_replay(self):
        """Build each paired contribution with rational arithmetic and a scalar resampler."""
        import math
        import random
        from collections import defaultdict
        from fractions import Fraction

        samples = defaultdict(list)
        for r in self.rows:
            samples[r["group"]].append(r["e5"])

        def contribution(words):
            counts = [sum(w[i] == "Y" for w in words) for i in [0, 2, 3]]
            return tuple(
                Fraction(counts[i] - counts[j], len(words))
                for i, j in [(1, 0), (2, 0), (1, 2)]
            )

        contributions = sorted(contribution(v) for v in samples.values())
        n = len(samples)
        self.assertEqual(n, 277)
        denominator = math.lcm(*(f.denominator for v in contributions for f in v))
        ticks = [int(v[2] * denominator) for v in contributions]
        rng = random.Random(51231)
        estimates = sorted(
            sum(ticks[int(rng.random() * n)] for _ in range(n)) / (n * denominator)
            for _ in range(10000)
        )
        contrast = self.study["summary"]["intervals"]["01-11"]
        self.assertAlmostEqual(
            contrast["delta"], float(sum(v[2] for v in contributions) / n)
        )
        self.assertEqual(contrast["bounds"], [estimates[83], estimates[-84]])

    def test_strict_gate_and_case_ids(self):
        self.assertEqual(
            [r["id"] for r in self.rows if r["e5"][0] == "Y" and r["e5"][2] != "Y"],
            [9, 82, 137, 275],
        )
        self.assertEqual(self.study["summary"]["production"], "HOLD")

    def test_bounded_union_does_not_link_missing_titles(self):
        from research.afriqa_overlap import overlap

        result = overlap(
            [{"question": "Wapi 1?", "title": "", "context": "Elsewhere"}],
            [source(1, None)],
        )
        self.assertEqual(result["question_lang"], 1)
        self.assertEqual(result["title"], 0)


class TransferTests(unittest.TestCase):
    def setUp(self):
        import json

        from research.afriqa import HISTORY
        from research.afriqa_review import expected_review

        self.study = json.loads(HISTORY.read_text())
        self.review = expected_review(self.study, "e5", "mt", "all", "01", "gain")

    def test_gains_cannot_clear_block(self):
        from research.afriqa_review import confirm

        self.assertEqual(len(self.review["selected_cases"]), 35)
        self.assertEqual(confirm(self.study, self.review), ("BLOCK", 4))

    def test_edited_decision_or_false_counts(self):
        import copy

        from research.afriqa_review import confirm

        for key, val in [
            ("comparison", "Hold"),
            ("unexpected", "PASS"),
            ("production", "PASS"),
            ("events_sha256", "0" * 64),
        ]:
            with self.assertRaises(ValueError):
                confirm(self.study, {**self.review, key: val})
        forged = copy.deepcopy(self.review)
        forged["cohort"]["cells"]["01"]["losses"] = 0
        with self.assertRaises(ValueError):
            confirm(self.study, forged)
        forged = copy.deepcopy(self.review)
        forged["cohort"]["cells"]["00"]["losses"] = False
        with self.assertRaises(ValueError):
            confirm(self.study, forged)

    def test_truncated_export(self):
        from research.afriqa_review import confirm

        self.review["selected_cases"].pop()
        with self.assertRaises(ValueError):
            confirm(self.study, self.review)

    def test_control_and_human_comparisons_never_approve(self):
        from research.afriqa_review import confirm, expected_review

        for arm, cell in [("mt", "00"), ("human", "11")]:
            review = expected_review(
                self.study, "bm25", arm, "extractable", cell, "loss"
            )
            self.assertEqual(confirm(self.study, review)[0], "HOLD")
