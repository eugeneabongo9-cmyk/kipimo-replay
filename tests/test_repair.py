import copy
import json
import unittest

from research import repair
from research.afriqa import HISTORY
from research.field_qa import digest
from research.repair_audit import counts, proxies, replay
from research.repair_run import distinct, forms


class ProtocolTests(unittest.TestCase):
    def test_near_duplicate_in_either_language(self):
        rows = [
            {"question": "A b c d e", "translated_question": "one"},
            {"question": "f", "translated_question": "two"},
            {"question": "g", "translated_question": "TWO!"},
        ]
        self.assertEqual(list(distinct(rows, ["a B c d"])), [rows[1]])

    def test_bilingual_budget(self):
        self.assertEqual(forms("sw", "mt", "en"), ["mt", "en", "mt sw", "en sw"])
        self.assertEqual(forms("sw", "", "en"), ["", "en", "", "en sw"])

    def test_overlap_score(self):
        self.assertEqual(repair.chrf([[3, 3, 3]] * 8), 100)
        self.assertEqual(repair.chrf([[6, 6, 3]] * 8), 50)
        self.assertEqual(repair.chrf([[2, 3, 0]] * 8), 0)
        with self.assertRaises(ValueError):
            repair.chrf([[2, 1, 2]] * 8)

    def test_gain_and_loss(self):
        rows = [
            {"id": 1, "cells": "YSYS", "original": "S"},
            {"id": 2, "cells": "SYSS", "original": "Y"},
        ]
        result = repair.compare(rows, 0, 1)
        self.assertEqual(
            (result["gains"], result["losses"], result["delta"]), (1, 1, 0)
        )
        self.assertEqual(result["decision"], "BLOCK")
        self.assertEqual(repair.compare(rows, 1, 1)["decision"], "HOLD")

    def test_null_and_joint(self):
        rows = [{"id": i, "group": i, "cells": "YYYS"} for i in range(8)]
        result = repair.intervals(rows, draws=200)
        self.assertEqual(result["10"]["bounds"], [0, 0])
        self.assertEqual(result["11"]["delta"], -1)
        self.assertEqual(result["11"]["direction"], "inconclusive")
        self.assertEqual(repair.effects(rows)["interaction"], -8)


class RawAuditTests(unittest.TestCase):
    def setUp(self):
        self.source = "Mji wa Nairobi 🌱."
        self.row = {
            "id": 1,
            "context": self.source,
            "title": "Kenya",
            "question_lang": "Mji?",
            "question_translated": "City?",
            "answer_pivot": {"text": ["Nairobi"], "answer_start": [7]},
        }
        self.ev = {
            "id": 1,
            "src": digest(self.source),
            "opus": "city?",
            "nllb": "city?",
            "opus_cap": False,
            "nllb_cap": False,
            "spans": [[7, 14]] * 4,
        }

    def test_source_beats_matching_text(self):
        wrong = {**self.row, "context": "Hatua: Nairobi", "id": 2}
        other = {**self.ev, "id": 2, "src": digest(wrong["context"])}
        result = replay([self.row, wrong], [{**self.ev, "src": other["src"]}, other])
        self.assertEqual([r["cells"] for r in result], ["DDDD", "YYYY"])

    def test_unicode_span(self):
        self.row["answer_pivot"] = {"text": ["🌱"], "answer_start": [15]}
        self.ev["spans"] = [[15, 16], [14, 16], [0, 3], [0, 2]]
        result = replay([self.row], [self.ev])[0]
        self.assertEqual(result["cells"], "YYSS")

    def test_invalid_offsets(self):
        for s in ([0, 999], [True, 4], [1, 1], [-1, 3], None):
            with self.subTest(s=s), self.assertRaises(ValueError):
                replay([self.row], [{**self.ev, "spans": [s] * 4}])

    def test_preservation_requires_reference_and_all_terms(self):
        self.assertEqual(
            proxies(
                "Je, Nairobi 26 sasa?",
                "When in Nairobi 26?",
                ["When Nairobi?", "Who in Nairobi 26?"],
            ),
            ("01", "10"),
        )
        self.assertEqual(proxies("Kenya sasa?", "Kenya now?", ["x", "y"]), ("--", "--"))

    def test_punctuation_and_effective_order(self):
        self.assertEqual(repair.chrf(counts([("a?", "a?")])), 100)
        self.assertEqual(counts([("abc", "x")])[1], [0, 0, 0])
        self.assertEqual(repair.chrf(counts([("", "Who?")])), 0)


class ReaderEvidenceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.old = json.loads(HISTORY.read_text())["rows"]
        cls.bundle = json.loads(repair.HISTORY.read_text())
        cls.rows = cls.bundle["rows"]

    def test_permutation(self):
        repair.validate(self.rows[::-1], self.old)
        self.assertEqual(
            repair.intervals(self.rows, 200), repair.intervals(self.rows[::-1], 200)
        )

    def test_incomplete_or_duplicated(self):
        for rows in [self.rows[:-1], self.rows[1:] + [self.rows[1]]]:
            with self.assertRaises(ValueError):
                repair.validate(rows, self.old)

    def test_bad_cell(self):
        bad = copy.deepcopy(self.rows)
        bad[0]["cells"] = bad[0]["cells"][:-1]
        with self.assertRaisesRegex(ValueError, "Missing or invalid"):
            repair.validate(bad, self.old)

    def test_wrong_source_cannot_be_repaired(self):
        bad = copy.deepcopy(self.rows)
        next(r for r in bad if r["original"] == "D")["cells"] = "DDDY"
        with self.assertRaisesRegex(ValueError, "Reader changed"):
            repair.validate(bad, self.old)

    def test_old_answer_is_locked(self):
        bad = copy.deepcopy(self.rows)
        next(r for r in bad if r["cells"][0] == "Y")["cells"] = "SSSS"
        with self.assertRaisesRegex(ValueError, "Frozen baseline"):
            repair.validate(bad, self.old)

    def test_development_pairing(self):
        dev = copy.deepcopy(self.bundle["dev"])
        dev["checks"][-1] = dev["checks"][0]
        with self.assertRaises(ValueError):
            repair.dev_summary(dev)

    def test_filtered_gate(self):
        packet = repair.review(self.bundle, "00", "10", "gain")
        self.assertEqual(repair.confirm(self.bundle, packet)["decision"], "BLOCK")
        self.assertTrue(all(row["cells"][:2] == "SY" for row in packet["cases"]))
        packet["cohort"]["losses"] = 0
        with self.assertRaises(ValueError):
            repair.confirm(self.bundle, packet)

    def test_broken_packet(self):
        for name, value in [
            ("cases", []),
            ("target", "sw"),
            ("production", "PASS"),
            ("base", False),
            ("events_sha256", ""),
        ]:
            packet = repair.review(self.bundle, "00", "10", "prior")
            self.assertEqual([r["id"] for r in packet["cases"]], [9, 82, 137, 275])
            packet[name] = value
            with self.assertRaises(ValueError):
                repair.confirm(self.bundle, packet)


class ReviewWorkflowTests(unittest.TestCase):
    def setUp(self):
        from research.reader_review import packet

        self.cases = {
            i: ["Mji?", "</script><b>probe</b>", [["Town?", "A"], ["City?", "B"]]]
            for i in range(6)
        }
        self.a, self.b = [packet(self.cases, "1" * 32, slot) for slot in ("A", "B")]

    @staticmethod
    def votes(view):
        payload, key = view
        votes = {
            alias: [
                {"meaning": "preserved", "answer": "supported"},
                {"meaning": "changed", "answer": "partial"},
            ][:: (-1 if rev else 1)]
            for alias, (_, rev) in key.items()
        }
        return {**{k: payload[k] for k in ("slot", "schema", "batch")}, "votes": votes}

    def test_counterbalanced(self):
        from research.reader_review import parse, reconcile

        (_, a), (_, b) = self.a, self.b
        self.assertTrue(set(a).isdisjoint(b))
        self.assertEqual(sum(f for i, f in a.values()), 3)
        self.assertEqual({(i, 1 - f) for i, f in a.values()}, set(b.values()))
        first, second = [parse(self.votes(p), *p) for p in (self.a, self.b)]
        self.assertEqual(first, second)
        self.assertEqual(reconcile(first, second)["needs_review"], [])
        first[0, "nllb"]["answer"] = "unclear"
        out = reconcile(first, second)
        self.assertEqual(out["per_dimension"]["answer"], {"equal": 11, "total": 12})
        self.assertEqual(out["needs_review"][0]["translator"], "nllb")
        self.assertEqual(out["production"], "HOLD")

    def test_ambiguous_agreement_flagged(self):
        from research.reader_review import reconcile

        vote = {(1, "opus"): {"meaning": "unclear", "answer": "supported"}}
        self.assertEqual(len(reconcile(vote, vote)["needs_review"]), 1)

    def test_wrong_slot_missing_and_bad_rating(self):
        from research.reader_review import parse

        with self.assertRaises(ValueError):
            parse(self.votes(self.a), *self.b)
        v = self.votes(self.a)
        v["votes"].popitem()
        with self.assertRaises(ValueError):
            parse(v, *self.a)
        v = self.votes(self.a)
        next(iter(v["votes"].values()))[0]["answer"] = "pass"
        with self.assertRaises(ValueError):
            parse(v, *self.a)

    def test_blind_no_markup(self):
        from research.reader_review import render

        markup = render(self.a[0])
        self.assertNotIn("</script><b>probe", markup)
        self.assertNotIn("nllb", markup.lower())
        self.assertNotIn("opus", markup.lower())

    def test_span_description_is_diagnostic(self):
        from research.repair_audit import shape

        for prediction, gold, outcome in [
            ("July 1960", "1960", "L"),
            ("Anita", "Anita and Ben", "P"),
            ("Ohio.", "ohio", "F"),
            ("120", "20", "X"),
        ]:
            self.assertEqual(shape("S", prediction, gold), outcome)
            self.assertEqual(shape("D", prediction, gold), "D")

    def test_reference_bounds(self):
        # Separate straightforward bootstrap on unequal families, including a tie.
        from random import Random

        rows = [
            {"group": 1, "cells": "SYSS"},
            {"group": 1, "cells": "SSSS"},
            {"group": 2, "cells": "YSSS"},
            {"group": 3, "cells": "YYYY"},
        ]
        rng = Random(61031)
        values = [-1, 0, 0.5]
        means = sorted(
            sum(values[int(rng.random() * 3)] for _ in range(3)) / 3
            for _ in range(1200)
        )
        actual = repair.intervals(rows, 1200)["10"]
        self.assertEqual(actual["bounds"], [means[10], means[-11]])
        self.assertAlmostEqual(actual["delta"], -1 / 6)
