import copy
import itertools
import json
import unittest

from research import priority as p


def signal(i, old, new, change="answer"):
    return {"id": i, "old": old, "new": new, "change": change}


class QueueTests(unittest.TestCase):
    def setUp(self):
        self.rows = [
            signal(4, 9, 8),
            signal(5, 4, 1),
            signal(2, 6, 3),
            signal(9, 20, 0, "same"),
        ]

    def test_drop_and_controls(self):
        self.assertEqual(p.order(self.rows, "drop"), [2, 5, 4])
        self.assertEqual(p.order(self.rows, "old"), [4, 2, 5])
        self.assertEqual(p.order(self.rows, "new"), [5, 2, 4])

    def test_order_invariant(self):
        for seq in itertools.permutations(self.rows):
            self.assertEqual(p.order(seq, "drop"), [2, 5, 4])

    def test_signal_gate(self):
        for extra in [
            {"result": "YS"},
            {"old": True},
            {"id": -1},
            {"new": 0.0},
            {"old": -1},
            {"change": "label"},
        ]:
            with self.subTest(extra=extra), self.assertRaises(ValueError):
                p.order([{**self.rows[0], **extra}], "drop")
        with self.assertRaises(ValueError):
            p.order(self.rows * 2, "new")
        with self.assertRaises(ValueError):
            p.order(self.rows, "unknown")

    def test_no_labels_or_content_in_export(self):
        out = p.order(self.rows, "drop")
        self.assertTrue(all(type(i) is int for i in out))

    def test_random_range_by_enumeration(self):
        for n in range(9):
            for k in range(n + 1):
                for d in range(n + 1):
                    vals = sorted(
                        sum(i < k for i in v)
                        for v in itertools.combinations(range(n), d)
                    )
                    self.assertEqual(
                        p.chance(n, k, d)["range"],
                        [vals[(len(vals) - 1) // 40], vals[(39 * len(vals) - 1) // 40]],
                    )
                    self.assertAlmostEqual(
                        p.chance(n, k, d)["mean"], sum(vals) / len(vals), places=5
                    )

    def test_change_type(self):
        self.assertEqual(p.kind(("src", " x"), ("src", "x ")), "same")
        self.assertEqual(p.kind(("src", "x"), ("other", "x")), "source")
        self.assertEqual(p.kind(("src", "x"), ("src", "X")), "answer")
        self.assertEqual(p.kind(("src", "y"), ("other", "X")), "both")


class OutcomeTests(unittest.TestCase):
    def test_no_changes_no_error_or_approval(self):
        result, orders = p.summarize([{**signal(3, 8, 8, "same"), "result": "YY"}])
        self.assertEqual(result["decision"], "HOLD")
        self.assertEqual(orders["drop"], [])
        self.assertIsNone(result["budgets"]["10"]["drop"]["precision"])
        self.assertIsNone(result["budgets"]["10"]["drop"]["recall"])
        self.assertIsNone(result["last_loss"]["drop"])

    def test_tie_budget_and_hidden_loss(self):
        rows = [
            {**signal(i, 3, 2), "result": v}
            for i, v in enumerate(["SY", "SY", "SS", "YS"])
        ]
        summary, orders = p.summarize(rows)
        self.assertEqual(summary["decision"], "BLOCK")
        self.assertEqual(summary["last_loss"]["drop"], 4)
        self.assertEqual(summary["budgets"]["10"]["drop"]["missed"], 1)
        self.assertEqual(summary["budgets"]["25"]["review"], 1)
        p.reconcile(rows, summary, orders)
        orders["old"].reverse()
        with self.assertRaisesRegex(ValueError, "SQL queue"):
            p.reconcile(rows, summary, orders)

    def test_same_answer_different_passage(self):
        from research.field_qa import digest
        from research.priority_audit import scored

        good, other = "🌱 Nairobi.", "Nairobi in another document."
        a, b = digest(good), digest(other)
        events = [
            [
                {"source": a, "span": [2, 9], "margin": 2},
                {"source": b, "span": [0, 7], "margin": 1},
            ]
        ]

        def evaluate():
            return scored(
                [{"context": good}], events, {a: good, b: other}, [["City", "Nairobi"]]
            )[0]

        row = evaluate()
        self.assertEqual((row["result"], row["change"]), ("YD", "source"))
        for span in [[True, 3], [0, 100], [-1, 2], [2, 2], None]:
            events[0][1]["span"] = span
            with self.assertRaisesRegex(ValueError, "Bad span"):
                evaluate()

    def test_loss_hidden_by_change_flag(self):
        with self.assertRaisesRegex(ValueError, "omitted"):
            p.summarize([{**signal(1, 2, 3, "same"), "result": "YS"}])

    def test_null_result(self):
        result, orders = p.summarize([{**signal(2, 1, 3), "result": "SS"}])
        self.assertEqual(result["budgets"]["100"]["random"]["range"], [0, 0])
        self.assertIsNone(result["budgets"]["10"]["drop"]["recall"])
        self.assertEqual(orders["drop"], [2])

    def test_upper_bound(self):
        with self.assertRaises(ValueError):
            p.chance(3, 2, 4)
        self.assertEqual(p.chance(20, 20, 5)["range"], [5, 5])


class EvidenceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from research.repair import HISTORY

        cls.reader = json.loads(HISTORY.read_text())
        cls.study = json.loads(p.SNAPSHOT.read_text())

    def test_published_verification(self):
        self.assertEqual(self.study, p.verified(self.reader))

    def test_malformed_cohort(self):
        for edit in [
            "empty",
            "dup",
            "missing_arm",
            "same",
            "badmargin",
            "hide",
            "bool",
        ]:
            data = copy.deepcopy(self.study)
            part = data["cohorts"]["search"]
            rows = part["rows"]
            if edit == "empty":
                rows.pop()
            elif edit == "dup":
                rows[3] = rows[2]
            elif edit == "missing_arm":
                rows[7]["result"] = "Y"
            elif edit == "same":
                next(r for r in rows if r["result"] == "YD")["change"] = "same"
            elif edit == "badmargin":
                rows[9]["old"] = False
            elif edit == "hide":
                part["summary"]["losses"] = 0
            else:
                rows[0]["id"] = False
            with self.subTest(edit=edit), self.assertRaises(ValueError):
                p.inspect(data, self.reader)

    def test_prior_order_and_ids(self):
        # Seven gaps in AfriQA identifiers must not shift the underlying cases.
        cases = self.study["cohorts"]["reader"]["rows"]
        lookup = self.reader["rows"]
        self.assertEqual(
            [lookup[r["id"]]["id"] for r in cases if r["result"] == "YS"],
            [16, 51, 154, 173, 216, 289],
        )
        prior = copy.deepcopy(self.reader)
        prior["rows"][0]["cells"] = "YYYY"
        with self.assertRaisesRegex(ValueError, "Reader comparison"):
            p.inspect(self.study, prior)

    def test_queue_without_loss_still_blocks(self):
        request = p.packet(self.study, "search", "new", 27)
        scores = self.study["cohorts"]["search"]["rows"]
        self.assertTrue(all(scores[i]["result"] != "YD" for i in request["ids"]))
        self.assertEqual(p.confirm(self.study, request)["losses"], 13)
        self.assertNotIn("result", json.dumps(request))

    def test_corrupted_queue(self):
        sample = p.packet(self.study, "reader", "drop", 4)
        for patch in [
            {"ids": sample["ids"][::-1]},
            {"ids": sample["ids"][:-1]},
            {"ids": [1] * 4},
            {"budget": True},
            {"budget": 238},
            {"answer": "x"},
            {"queues_sha256": "0" * 64},
        ]:
            with self.assertRaises(ValueError):
                p.confirm(self.study, {**sample, **patch})

    def test_rerank_rejects_changed_pre_score_queue(self):
        data = copy.deepcopy(self.study)
        part = data["cohorts"]["search"]
        row = next(r for r in part["rows"] if r["change"] == "both" and r["id"] != 633)
        row.update(old=1_000_000_000, new=0)
        part["summary"] = p.summarize(part["rows"])[0]
        with self.assertRaisesRegex(ValueError, "blind queue"):
            p.inspect(data, self.reader)

    def test_untrusted_file(self):
        import tempfile
        from pathlib import Path

        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "attempt.json"
            for bad in ['{"id":1,"id":2}', " " * 2_000_001]:
                path.write_text(bad)
                with self.assertRaises(ValueError):
                    p.load_file(path)


class SplitAuditTests(unittest.TestCase):
    def test_new_sample_respects_article_and_context(self):
        from research.priority_audit import check_overlap

        old = {"title": "A", "context": "B", "question": "old"}
        new = {"title": "C", "context": "D", "question": "new"}
        check_overlap([old], [new])
        for field in ["title", "context", "question"]:
            with self.assertRaisesRegex(ValueError, "Overlapping"):
                check_overlap([old], [{**new, field: old[field].lower() + "!"}])

    def test_exact_boundary_and_normalization(self):
        from research.priority_audit import check_overlap

        a = {"title": "Old", "context": "Body", "question": "A Ｂ C D"}
        b = {"title": "Other", "context": "Paragraph", "question": "D B C A E"}
        with self.assertRaisesRegex(ValueError, "Near duplicate"):
            check_overlap([a], [b])
        with self.assertRaisesRegex(ValueError, "Near duplicate"):
            check_overlap([], [a, b])
        check_overlap([a], [{**b, "question": "D B C A E F"}])
