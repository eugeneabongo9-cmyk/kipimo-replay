"""Check external trace compatibility and counterexamples."""

import unittest

from kipimo.compare import compare


def example():
    return {
        "schema": "kipimo.case.v1",
        "variant": "qa-v2",
        "question": ["Q", "en", "Which gate?"],
        "gold": ["B", "east"],
        "passages": {"east": "Gate B", "west": "Gate A"},
        "events": [
            {
                "id": "Q",
                "lang": "en",
                "cell": cell,
                "hits": ["east", "west"],
                "answer": "B",
                "citation": "east",
            }
            for cell in ("00", "10", "01", "11")
        ],
    }


class CaseTests(unittest.TestCase):
    def test_joint_fault(self):
        case = example()
        case["events"][3].update(answer="A", citation="west")
        r = compare([case])
        self.assertEqual(r["outcome"], "REGRESSION")
        self.assertEqual(r["languages"]["en"]["interaction"], -1)

    def test_incorrect_evidence(self):
        case = example()
        case["events"][3].update(citation="west")
        self.assertEqual(compare([case])["regressions"], ["en"])

    def test_timeout_as_failure(self):
        case = example()
        case["gold"] = [None, None]
        for event in case["events"]:
            event.update(answer=None, citation=None)
        case["events"][3]["status"] = "timeout"
        self.assertEqual(compare([case])["regressions"], ["en"])

    def test_context_mismatch(self):
        case = example()
        case["events"][1]["hits"].reverse()
        with self.assertRaisesRegex(ValueError, "Context"):
            compare([case])

    def test_single_version(self):
        case = example()
        with self.assertRaisesRegex(ValueError, "Duplicate"):
            compare([case, case])
        case["variant"] = "v3"
        case["question"][1] = "sw"
        for e in case["events"]:
            e["lang"] = "sw"
        with self.assertRaisesRegex(ValueError, "single candidate"):
            compare([example(), case])

    def test_control(self):
        self.assertEqual(compare([example()])["outcome"], "NO_OBSERVED_LOSS")


class RegressionTests(unittest.TestCase):
    def test_loss_hidden_by_gain(self):
        a, b = example(), example()
        a["events"][-1]["status"] = "timeout"
        b["question"][0] = "B"
        for row in b["events"]:
            row["id"] = "B"
        b["events"][0].update(answer=None, citation=None)
        result = compare([a, b])
        self.assertEqual(result["languages"]["en"]["total"], 0)
        self.assertEqual(result["outcome"], "MASKED_LOSS")
        self.assertEqual(result["languages"]["en"]["lost_ids"], ["Q"])
        self.assertEqual(result["languages"]["en"]["gained_ids"], ["B"])
        self.assertEqual(compare([b, a]), result)

    def test_rollback_choices(self):
        for search, reader, expected in [
            (0, 0, "restore_both"),
            (1, 0, "restore_reader"),
            (0, 1, "restore_search"),
            (1, 1, "either_rollback"),
        ]:
            case = example()
            for e, y in zip(case["events"], [1, search, reader, 0]):
                if not y:
                    e.update(status="error")
            result = compare([case])["languages"]["en"]
            self.assertEqual(result["rollback"], {"Q": expected})
            self.assertEqual(result["lost_fraction_of_baseline"], 1)
            self.assertEqual(result["negative_flip_rate"], 1)

    def test_no_old_success_has_no_conditional_rate(self):
        case = example()
        case["events"][0]["status"] = "timeout"
        entry = compare([case])["languages"]["en"]
        self.assertIsNone(entry["lost_fraction_of_baseline"])
        self.assertEqual(entry["negative_flip_rate"], 0)

    def test_complete_binary_table(self):
        import itertools

        for a, b, c, d in itertools.product(range(2), repeat=4):
            case = example()
            for e, y in zip(case["events"], [a, b, c, d]):
                if not y:
                    e.update(answer=None, citation=None)
            result = compare([case])["languages"]["en"]
            self.assertEqual(result["gains"] - result["losses"], d - a)
            self.assertEqual(
                result["search_effect"]
                + result["reader_effect"]
                + result["interaction"],
                d - a,
            )
            self.assertEqual(result["lost_ids"], ["Q"] if a > d else [])

    def test_published_case_recount(self):
        from research.flips import recount

        # m.s.b. first, in 00, 01, 10, 11 order
        block = recount({"articles": ["8a", "cef", "1"]})
        self.assertEqual(block["00-11"]["losses"], 4)
        self.assertEqual(block["00-11"]["gains"], 1)
        self.assertEqual(set(block["00-11"]["rollback"].values()), {1})
        self.assertEqual(block["01-11"]["losses"], 2)
