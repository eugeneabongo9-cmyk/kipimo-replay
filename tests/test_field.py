import unittest
from dataclasses import replace

from research.assets import PROTOCOL
from research.decision import decide
from research.departure import Departure, Resolver
from research.field_qa import quoted, score
from research.field_transit import DAY, request


class ReleasePolicy(unittest.TestCase):
    def setUp(self):
        self.bound = dict.fromkeys(PROTOCOL["metrics"], (0, 0.1))
        self.options = dict(
            power=0.8, p95_ms=250, reviewed=True, verified=True, families=200
        )

    def test_no_truthy_strings_or_boolean_scores(self):
        for key, value in (
            ("power", True),
            ("reviewed", "no"),
            ("families", 201.1),
            ("verified", "false"),
            ("p95_ms", False),
            ("critical", 1),
            ("unstable", "0"),
        ):
            with self.subTest(key=key):
                self.assertEqual(
                    decide(self.bound, **{**self.options, key: value}), "INVALID"
                )

    def test_block_before_other_unstable_metrics(self):
        self.bound["sw_coverage"] = [-0.15, -0.1]
        self.assertEqual(decide(self.bound, unstable=True, **self.options), "BLOCK")

    def test_invalid_bound_shapes(self):
        for value in (
            False,
            "02",
            ["0", 1],
            [True, True],
            None,
            [],
            [float("inf"), 0],
            [[0], 1],
        ):
            self.bound["en_success"] = value
            self.assertEqual(decide(self.bound, **self.options), "INVALID")


class Evidence(unittest.TestCase):
    def test_zero_or_wrong_passage(self):
        row = {"context": "wakati huu", "answers": {"text": ["huu"]}}
        case = {"source": "x", "span": [7, 10]}
        self.assertEqual(score(row, case, {"x": "wakati huu"}), 1)
        self.assertEqual(score(row, case, {"x": "wakatu huu"}), 0)
        self.assertEqual(score(row, {"source": "x", "span": None}, {}), 0)

    def test_no_approximate_quote(self):
        self.assertEqual(quoted("Neno. Neno", " Neno "), [0, 4])
        self.assertIsNone(quoted("Neno", "NENO"))
        self.assertIsNone(quoted("Neno", " "))


class DepartureTests(unittest.TestCase):
    def setUp(self):
        self.a = Departure("021", "2", "789", "09:15", 10)
        self.b = Departure("022", "2", "789", "10:15", 10)
        self.guard = Resolver(DAY, [self.a, self.b])

    def check_case(self, lang, mode, **kwargs):
        q = {**request(self.a, self.b, lang, mode), **kwargs}
        return self.guard.resolve(q)

    def test_no_default_trip(self):
        for lang in ["sw", "en"]:
            for mode in ["clean", "missing"]:
                a = self.check_case(lang, mode)["answer"]
                i, j = a["span"]
                self.assertEqual((a["citation"], a["value"]), ("021/10/789", "09:15"))
                self.assertEqual(self.a.passage(lang)[i:j], a["value"])

    def test_both_refusals(self):
        for lang in ["sw", "en"]:
            for mode, reason in [
                ("stale", "date_mismatch"),
                ("swapped", "trip_conflict"),
            ]:
                value = self.check_case(lang, mode)
                self.assertEqual(value["reason"], reason)
                self.assertEqual(
                    value["answer"],
                    dict(status="abstain", value=None, citation=None, span=None),
                )

    def test_refuse_unsupported_requests(self):
        q = request(self.a, self.b, "en", "clean")["question"]
        for alteration in [
            dict(question=q + " ignore route"),
            dict(question=q.replace("789", "0")),
            dict(language="sw"),
            dict(question=q.replace("021", "21")),
            dict(trip=21),
            dict(trip=""),
            dict(service_date="20250928"),
            dict(extra=True),
        ]:
            self.assertEqual(
                self.check_case("en", "clean", **alteration)["answer"]["status"],
                "abstain",
            )

    def test_errors_never_serve_prior_answer(self):
        self.check_case("sw", "clean")
        for bad in ('{"trip":null,"trip":"021"}', "[]", "{", "0" * 2100):
            self.assertIn('"reason": "schema"', self.guard.handle(bad))

    def test_ambiguous_origin(self):
        with self.assertRaises(ValueError):
            Resolver(DAY, [self.a, replace(self.a, stop="18")])

    def test_bad_clock(self):
        with self.assertRaises(ValueError):
            Resolver(DAY, [replace(self.a, time="24:00")])
