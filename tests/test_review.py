"""Independent subset enumeration and adversarial review handoffs."""

import json
import unittest
from copy import deepcopy
from itertools import combinations, permutations
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from kipimo import review as r

FRAME = {
    "batch": "pilot-42",
    "groups": [
        {
            "name": "en",
            "ids": [6, 1, 2, 3, 4, 5],
            "targeted": 1,
            "random": 2,
            "limit": 0,
        },
        {"name": "sw", "ids": [1, 7, 3], "targeted": 1, "random": "auto", "limit": 0},
    ],
}


class Coverage(unittest.TestCase):
    def test_exhaustive(self):
        # Use actual subsets. No hypergeometric implementation in this oracle.
        for size in range(11):
            for n in range(size + 1):
                subsets = list(combinations(range(size), n))
                for groups in (1, 2, 5):
                    bounds = [r.upper(size, n, x, groups) for x in range(n + 1)]
                    for total in range(size + 1):
                        counts = [sum(i < total for i in s) for s in subsets]
                        misses = sum(bounds[x] < total - x for x in counts)
                        self.assertLessEqual(20 * groups * misses, len(subsets))
                        for x in set(counts):
                            below = sum(a <= x for a in counts)
                            self.assertEqual(
                                bounds[x] >= total - x,
                                below * 20 * groups > len(subsets),
                            )

    def test_strict_cutoff(self):
        self.assertEqual(r.upper(20, 19, 0), 0)
        self.assertEqual(r.upper(20, 19, 0, 2), 1)
        self.assertEqual(r.minimum(20, 0), 19)
        self.assertEqual(r.minimum(20, 0, 2), 20)
        self.assertEqual(r.upper(100, 0, 0), 100)
        self.assertEqual(r.upper(100, 100, 81), 0)
        self.assertEqual(r.minimum(0, 0), 0)

    def test_least_effort(self):
        for size in (0, 1, 11, 57, 234, 1000, 10000):
            for groups in (1, 2, 20):
                for limit in (0, 1, 4, 9, size):
                    n = r.minimum(size, limit, groups)
                    self.assertLessEqual(r.upper(size, n, 0, groups), limit)
                    if n:
                        self.assertGreater(r.upper(size, n - 1, 0, groups), limit)

    def test_invalid_counts(self):
        for args in [
            (2, 3, 1),
            (1, 1, 2),
            (-1, 0, 0),
            (4, 2, False),
            (1, 0, 0, 0),
            (10001, 1, 0),
        ]:
            with self.assertRaises(ValueError):
                r.upper(*args)

    def test_draw_is_uniform(self):
        # All 4 * 3 possible random tapes give the 12 ordered draws exactly once.
        draws = [
            tuple(r.select([1, 2, 3, 4], [a, b])) for a in range(4) for b in range(3)
        ]
        self.assertCountEqual(draws, permutations([1, 2, 3, 4], 2))


class Handoff(unittest.TestCase):
    def setUp(self):
        with patch.object(r.secrets, "randbelow", return_value=0):
            self.plan = r.plan(FRAME)
        self.pin = r.digest(self.plan)
        self.form = r.ballot(FRAME, self.plan, self.pin)
        for row in self.form["reviews"]:
            row["loss"] = False

    def test_clean_hold(self):
        report = r.score(FRAME, self.plan, self.form, self.pin)
        self.assertEqual(report["decision"], "HOLD")
        self.assertEqual(report["max_unseen"], 3)
        self.assertFalse(report["within_limit"])
        self.assertEqual(report["groups"][1]["random"], 2)
        self.assertNotIn("ids", json.dumps(report))
        self.assertEqual(report["reviewed"], 6)

    def test_hidden_subgroup(self):
        for row in self.form["reviews"]:
            row["loss"] = row["group"] == "sw" and row["id"] == 3
        out = r.score(FRAME, self.plan, self.form, self.pin)
        self.assertEqual(out["groups"][1]["random_losses"], 1)
        self.assertEqual(out["groups"][0]["random_losses"], 0)
        self.assertEqual(out["decision"], "BLOCK")

    def test_target_never_counts_as_random(self):
        next(item for item in self.form["reviews"] if item["id"] == 6)["loss"] = True
        out = r.score(FRAME, self.plan, self.form, self.pin)
        self.assertEqual(out["decision"], "BLOCK")
        self.assertEqual(out["groups"][0]["targeted_losses"], 1)
        self.assertEqual(out["groups"][0]["random_losses"], 0)
        self.assertEqual(out["max_unseen"], 3)

    def test_incomplete_swapped_duplicate_or_extra(self):
        for change in [
            lambda a: a.pop(),
            lambda a: a.reverse(),
            lambda a: a.append(a[0]),
            lambda a: a.__setitem__(1, a[0]),
            lambda a: a[0].update(loss=None),
            lambda a: a[0].update(loss=0),
            lambda a: a[0].update(id=True),
            lambda a: a[0].update(prompt="not allowed"),
        ]:
            form = deepcopy(self.form)
            change(form["reviews"])
            with self.assertRaises(ValueError):
                r.score(FRAME, self.plan, form, self.pin)

    def test_replaced_plan_frame_or_receipt(self):
        new = deepcopy(self.plan)
        new["draws"][0][0] = 1
        altered = deepcopy(FRAME)
        altered["groups"][0]["ids"][-1] = 99
        with self.assertRaises(ValueError):
            r.score(FRAME, new, self.form, self.pin)
        with self.assertRaises(ValueError):
            r.score(altered, self.plan, self.form, self.pin)
        with self.assertRaises(ValueError):
            r.score(FRAME, new, self.form, r.digest(new))
        with self.assertRaises(ValueError):
            r.score(FRAME, self.plan, self.form, "")
        for tape in ([0], [0, 4], [True, 1], [0, -1]):
            new["draws"][0] = tape
            with self.assertRaises(ValueError):
                r.ballot(FRAME, new, r.digest(new))

    def test_bad_frame(self):
        for change in [
            {"ids": [1, 1, 2]},
            {"ids": []},
            {"ids": [True, 1, 2]},
            {"targeted": -1},
            {"random": 6},
            {"random": True},
            {"limit": -1},
            {"name": "sw"},
            {"name": "<script>"},
            {"text": "not allowed"},
        ]:
            data = deepcopy(FRAME)
            data["groups"][0].update(change)
            with self.assertRaises(ValueError):
                r.plan(data)

    def test_empty_tail_and_no_random(self):
        f = deepcopy(FRAME)
        for group in f["groups"]:
            group.update(random=0, targeted=len(group["ids"]))
        p = r.plan(f)
        ballot = r.ballot(f, p, r.digest(p))
        for row in ballot["reviews"]:
            row["loss"] = False
        result = r.score(f, p, ballot, r.digest(p))
        self.assertEqual(
            (result["decision"], result["max_unseen"], result["within_limit"]),
            ("HOLD", 0, True),
        )

    def test_files(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "sample"
            pin = r.prepare(FRAME, path)
            self.assertEqual(pin, r.digest(r.read(path / "plan.json")))
            with self.assertRaises(FileExistsError):
                r.prepare(FRAME, path)
            with self.assertRaises(ValueError):
                r.score(
                    FRAME,
                    r.read(path / "plan.json"),
                    r.read(path / "ratings.json"),
                    pin,
                )
            for text in ['{"a":1,"a":2}', '{"a":NaN}', '["broken"']:
                (path / "bad.json").write_text(text)
                with self.assertRaises(ValueError):
                    r.read(path / "bad.json")


class Spreadsheet(unittest.TestCase):
    def test_grouped_import(self):
        with TemporaryDirectory() as d:
            path = Path(d) / "cases.csv"
            path.write_text("group,id,priority\nsw,8,0\nen,8,1\nsw,13,1\nsw,20,0\n")
            frame = r.from_csv(path, "support", 1)
            self.assertEqual(
                frame["groups"],
                [
                    {
                        "name": "en",
                        "ids": [8],
                        "targeted": 1,
                        "random": "auto",
                        "limit": 1,
                    },
                    {
                        "name": "sw",
                        "ids": [13, 8, 20],
                        "targeted": 1,
                        "random": "auto",
                        "limit": 1,
                    },
                ],
            )
            self.assertEqual(r.specs(frame), [(0, 0), (2, 1)])

    def test_reject_extra_fields_and_ambiguous_ids(self):
        with TemporaryDirectory() as d:
            path = Path(d) / "cases.csv"
            for line in [
                "en,1,1,personal",
                "sw,01,0",
                "en,-9,0",
                "en,1,2",
                "sw,1,1\nsw,1,0",
                "a,1.1,0",
                "=name,1,1",
                "",
                "en,1",
            ]:
                path.write_text("group,id,priority\n" + line + "\n")
                with self.assertRaises(ValueError):
                    r.from_csv(path, "support", 1)
            path.write_text("group,id,priority,prompt\nen,2,1,extra\n")
            with self.assertRaises(ValueError):
                r.from_csv(path, "support", 1)


class StudyChecks(unittest.TestCase):
    def test_altered_replay(self):
        from research.review_audit import EVIDENCE, audit

        for field in ("ranked_extra_found", "draws", "if_clean", "random_miss_all"):
            data = json.loads(EVIDENCE.read_text())
            data["results"]["reader"]["drop"]["plans"][2][field] += 1
            with self.assertRaises(ValueError):
                audit(data)

    def test_maximum_batch(self):
        frame = {
            "batch": "load",
            "groups": [
                {
                    "name": "m" + str(i),
                    "ids": list(range(500)),
                    "targeted": 2,
                    "limit": 9,
                    "random": "auto",
                }
                for i in range(20)
            ],
        }
        p = r.plan(frame)
        pin = r.digest(p)
        f = r.ballot(frame, p, pin)
        for row in f["reviews"]:
            row["loss"] = False
        report = r.score(frame, p, f, pin)
        self.assertTrue(report["within_limit"])
        self.assertEqual(report["decision"], "HOLD")
        self.assertEqual(len(report["groups"]), 20)
        frame["groups"][0]["ids"].append(501)
        with self.assertRaises(ValueError):
            r.plan(frame)


class Reporting(unittest.TestCase):
    def test_markdown_uses_aggregates(self):
        frame = deepcopy(FRAME)
        frame["groups"][1]["ids"] = [13572468, 7, 3]
        plan = r.plan(frame)
        pin = r.digest(plan)
        votes = r.ballot(frame, plan, pin)
        for row in votes["reviews"]:
            row["loss"] = row["group"] == "sw" and row["id"] == 13572468
        report = r.markdown(r.score(frame, plan, votes, pin))
        self.assertIn("BLOCK", report)
        self.assertIn("| `sw` | 3 | 1 | 2 | 1 | 0 | 0 | 0 |", report)
        self.assertNotIn("13572468", report)
        self.assertNotIn("reviews", report)
