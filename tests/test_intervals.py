import unittest

from research.interval_check import check, inclusion, masses, quantiles


class IntervalTests(unittest.TestCase):
    def test_one_trial_has_no_percentile_coverage_in_the_interior(self):
        self.assertEqual(quantiles(1), [(0, 0), (1, 1)])
        self.assertEqual(inclusion(1, 50)[0], [(False, True), (False, True)])
        self.assertEqual(
            inclusion(2, 50),
            ([(False, True), (True, True), (False, True)], [2500, 5000, 2500]),
        )

    def test_independent_integer_oracle(self):
        self.assertEqual(masses(3, 1, 4), [27, 27, 9, 1])
        left, weights = inclusion(75, 3)
        right, other = inclusion(75, 97)
        self.assertEqual(left, right[::-1])
        self.assertEqual(weights, other[::-1])
        self.assertEqual(sum(weights), 100**75)

    def test_boundaries(self):
        self.assertEqual(inclusion(75, 100)[0][-1], (True, True))
        self.assertEqual(inclusion(75, 0)[0][0], (True, True))
        self.assertFalse(inclusion(75, 99)[0][-1][0])
        for n, p in ((True, 2), (2, -1), (2, 101), (301, 34), (0, 90)):
            with self.assertRaises(ValueError):
                inclusion(n, p)

    def test_near_boundary_undercoverage(self):
        result = check(75, 97)
        # A perfect sample alone excludes the true rate at least .97**75 of the time.
        self.assertLessEqual(
            result["percentile"]["enumerated"], 1 - 0.97**75 + 0.000001
        )
        self.assertGreaterEqual(result["exact_binomial"]["enumerated"], 0.99)
