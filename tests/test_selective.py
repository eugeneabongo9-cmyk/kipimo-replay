import unittest

from research.selective import choose, metrics, screen, validate
from research.selective_run import FamilyFilter, candidates


class SamplingTests(unittest.TestCase):
    def test_missing_source(self):
        order = [("a", 8), ("b", 7), ("c", 6)]
        self.assertEqual(candidates(order, "a"), [("b", 7), ("c", 6)])
        self.assertEqual(candidates(order, "z"), order[:2])
        self.assertEqual(candidates([("a", 1)], "a"), [])
        self.assertEqual(order[0], ("a", 8))

    def test_repeats(self):
        f = FamilyFilter()
        item = {"title": "Miji", "question": "A b c d e?", "context": "Jiji moja"}
        self.assertTrue(f.take(item))
        for k, value in item.items():
            self.assertFalse(f.take({**{key: key for key in item}, k: value.upper()}))
        self.assertFalse(
            f.take({"title": "T", "question": "b a d c", "context": "Body"})
        )
        self.assertTrue(
            f.take({"title": "T", "question": "which station", "context": "Body"})
        )


def generated():
    return {
        l: [
            [
                [1, 400000, 400000],
                [int(i % 3 > 0), 500000, (i % 10 + 1) * 100000],
                [0, 75000, 75000],
                [0, 25000, 25000],
            ]
            for i in range(225)
        ]
        for l in ["sw", "en"]
    }


class ConfidenceTests(unittest.TestCase):
    def test_inclusive_rule(self):
        block = generated()["en"]
        self.assertEqual(metrics(block, 0, 400000)["intact_answers"], 225)
        self.assertEqual(metrics(block, 0, 400001)["intact_answers"], 0)
        self.assertEqual(metrics(block, 0, 75000)["removed_quotes"], 225)
        self.assertEqual(metrics(block, 0, 75001)["removed_quotes"], 0)

    def test_cannot_report_zero_risk_by_silence(self):
        result = metrics(generated()["en"], 1, 1000001)
        self.assertEqual(result["success"], 225)
        self.assertIsNone(result["error_given_quote"])
        self.assertEqual(result["intact_answers"], 0)

    def test_select_lowest_maximum(self):
        self.assertEqual(choose(generated()), 100000)

    def test_coverage_by_slice(self):
        data = generated()
        for r in data["sw"][:46]:
            r[0][2] = 0
        self.assertEqual(choose(data), 0)
        data["sw"][45][0][2] = 100000
        self.assertEqual(choose(data), 100000)

    def test_missing_prediction(self):
        data = generated()
        data["sw"][8][0] = None
        validate(data)
        self.assertEqual(metrics(data["sw"], 0, 0)["intact_answers"], 224)
        data["en"][0][3] = None
        with self.assertRaisesRegex(ValueError, "dense"):
            validate(data)

    def test_missing_condition_and_language(self):
        data = generated()
        data["sw"][0].pop()
        with self.assertRaisesRegex(ValueError, "condition"):
            validate(data)
        del data["sw"]
        with self.assertRaisesRegex(ValueError, "language"):
            validate(data)

    def test_dropped_row_rejected(self):
        data = generated()
        data["sw"].pop()
        with self.assertRaisesRegex(ValueError, "family count"):
            choose(data)

    def test_removed_cannot_be_supported(self):
        data = generated()
        data["sw"][12][2][0] = 1
        with self.assertRaises(ValueError):
            validate(data)

    def test_invalid_confidence(self):
        for x in [1.0, True, 1000001, -1, None, float("nan")]:
            data = generated()
            data["en"][123][1][2] = x
            with self.assertRaises(ValueError):
                validate(data)

    def test_brier(self):
        from research.selective import calibration

        test = [[[1, 1000000, 500000], None, [0, 0, 500000], None]]
        self.assertEqual(calibration(test, 0, 1)["brier"], 0)
        self.assertEqual(calibration(test, 0, 2)["brier"], 0.25)
        self.assertEqual(
            calibration(test, 0, 2)["bins_n_sum_ppm_correct"][5], [2, 1000000, 1]
        )

    def test_screen_boundaries(self):
        good = {
            "sw": [0.01, 0.02],
            "en": [0.02, 0.05],
            "macro": [0.01, 0.04],
            "en_coverage": [0.75, 0.9],
            "sw_coverage": [0.8, 0.94],
        }
        self.assertEqual(screen(good), "PASS")
        self.assertEqual(screen({**good, "en": [0, 0.2]}), "HOLD")
        self.assertEqual(screen({**good, "sw": [-0.1, 0]}), "FAIL")
        self.assertEqual(screen({**good, "sw_coverage": [0.60, 0.71]}), "FAIL")
        self.assertEqual(screen({**good, "en_coverage": [0.65, 0.75]}), "HOLD")
        self.assertEqual(screen({**good, "macro": [0.08, 0.08]}), "HOLD")
        for b in [[0.01, -0.01], [True, 0.2], [float("inf"), 1], [], [-0.1, 1]]:
            self.assertEqual(
                screen({**good, "sw": [-0.1, 0], "en_coverage": b}), "INVALID"
            )
        self.assertEqual(screen({}), "INVALID")

    def test_sql_finds_forged_failure_counts(self):
        from research.selective import effects
        from research.selective_audit import recount

        rows = generated()
        summary = {
            "threshold_ppm": 100000,
            "languages": {k: effects(v, 100000) for k, v in rows.items()},
        }
        recount(rows, summary)
        summary["languages"]["en"]["cells"]["11"]["intact_correct"] += 1
        with self.assertRaisesRegex(ValueError, "SQL"):
            recount(rows, summary)

    def test_break_even(self):
        from research.selective import effects

        sample = [[[1, 0, 1], [1, 0, 1], [0, 0, 1], [0, 0, 1]]]
        result = effects(sample, 500000)
        self.assertEqual(result["break_even"], 0.5)
        self.assertEqual(result["total"], 0)
        self.assertEqual(result["lost_correct"], 1)
        self.assertIsNone(effects(sample, 0)["break_even"])

    def test_independent_scalar_confidence(self):
        from research.selective_audit import verify_policy

        model = {
            name: {"weights": [1], "scale": [1], "center": [0], "bias": 0}
            for name in ["fit", "scale"]
        }
        features = {"sw": [[([0], 1)]]}
        actual = {"sw": [[[1, 500000, 500000]]]}
        verify_policy(features, model, actual)
        actual["sw"][0][0][-1] = 499999
        with self.assertRaisesRegex(ValueError, "probability"):
            verify_policy(features, model, actual)

    def test_corrupted_label(self):
        import json
        import tempfile
        from hashlib import sha256
        from pathlib import Path

        from research.selective_fit import load

        raw = [{"id": "Q", "context": "Gate A"}]
        event = {
            "id": "Q",
            "runs": [
                {"span": [0, 4], "x": [0] * 8, "doc": sha256(b"Gate A").hexdigest()}
            ]
            * 4,
        }
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "raw.json"
            path.write_text(json.dumps([event]))
            with self.assertRaisesRegex(ValueError, "support"):
                load(raw, path, {"Q": {"B"}})
            with self.assertRaisesRegex(ValueError, "source"):
                load(raw, path, {"Q": {"A"}})


class PlanningTests(unittest.TestCase):
    def test_count_is_minimal_by_integer_arithmetic(self):
        from research.review_size import plan

        for k in (1, 2, 4):
            value = plan(comparisons=k)
            n = value["minimum_if_zero_failures"]
            self.assertLessEqual((99**n) * 20 * k, 100**n)
            self.assertGreater((99 ** (n - 1)) * 20 * k, 100 ** (n - 1))
            self.assertAlmostEqual(
                (1 - value["upper_if_zero_failures"]) ** 240, 0.05 / k
            )

    def test_no_claim_for_bad_inputs(self):
        from research.review_size import plan

        for v in (
            {"families": True},
            {"comparisons": 0},
            {"target": 0},
            {"alpha": float("nan")},
        ):
            with self.assertRaises(ValueError):
                plan(**v)

    def test_second_selector_protects_smallest_slice(self):
        from research.pilot import boundary

        study = generated()
        for row in study["en"][:46]:
            row[0][2] = 32111
        self.assertEqual(boundary(study), 32111)
        study["en"].reverse()
        self.assertEqual(boundary(study), 32111)

    def test_stable_grouping(self):
        import random
        from unittest.mock import patch

        from research.pilot import bootstrap
        from research.selective import PLAN, bounds

        data = generated()
        with patch.dict(PLAN, {"draws": 500}):
            initial = bounds(data, 300000)
            self.assertEqual(bootstrap(data, 300000, 225), initial)
            for cases in data.values():
                random.Random(42).shuffle(cases)
            self.assertEqual(bounds(data, 300000), initial)
