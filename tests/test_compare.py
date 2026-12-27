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
