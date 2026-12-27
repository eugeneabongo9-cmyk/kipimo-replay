"""Numerical sanity checks. Run with the study dependencies installed."""

import unittest

import numpy as np

from research.audit import load, scores
from research.decision import paired
from research.models import grounded
from research.ranking import logistic, order


class ResearchChecks(unittest.TestCase):
    def test_ranking_sign(self):
        w = logistic([[1.0, -1.0]] * 4, [1, 1, 1, 1])
        self.assertEqual(
            order({"negative": [0.0, 1.0], "positive": [1.0, 0.0]}, w)[0], "positive"
        )

    def test_span(self):
        self.assertEqual(grounded("08:10", "Now 08:10.", "p")["span"], [4, 9])
        self.assertEqual(grounded("09:10", "Now 08:10.", "p")["status"], "invalid")

    def test_bad_train(self):
        with self.assertRaises(ValueError):
            logistic([[np.nan]], [1])

    def test_missing_pair(self):
        with self.assertRaisesRegex(ValueError, "Missing route"):
            paired(load("study-events")[1:])

    def test_duplicate_pair(self):
        rows = load("study-events")
        with self.assertRaisesRegex(ValueError, "Duplicate"):
            paired(rows + [rows[0]])

    def test_false_improvement(self):
        summary = load("study")
        summary["counts"]["en"]["00"] += 1
        with self.assertRaisesRegex(ValueError, "summary drift"):
            scores(load("study-events"), summary)

    def test_input_order(self):
        rows = load("study-events")
        self.assertEqual(paired(rows), paired(rows[::-1]))


if __name__ == "__main__":
    unittest.main()
