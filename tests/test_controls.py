"""Executable acceptance criteria and negative controls for the timetable replay."""

import json
import random
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from kipimo import audit, replay


class Controls(unittest.TestCase):
    def test_protected_language_can_regress_while_total_rises(self):
        report = replay.run("candidate")
        c = report["counts"]
        self.assertEqual(
            [c["all"][k] for k in ("00", "10", "01", "11")], [11, 9, 15, 13]
        )
        self.assertEqual(c["en"]["11"] - c["en"]["00"], 4)
        self.assertEqual(c["sw"]["11"] - c["sw"]["00"], -2)
        self.assertEqual(audit.audit(report, "candidate"), "BLOCK_FIXTURE")

    def test_repair_does_not_conceal_residual_error(self):
        report = replay.run("repair")
        self.assertEqual(audit.audit(report, "repair"), "PASS_FIXTURE")
        gold = replay.fixture("gold")
        failures = [
            r["id"]
            for r in report["events"]
            if r["cell"] == "11" and [r["answer"], r["citation"]] != gold[r["id"]]
        ]
        self.assertEqual(failures, ["EN-08"])

    def test_original_passages_are_shared_across_readers(self):
        for v in ("candidate", "repair"):
            events = replay.run(v)["events"]
            pairs = {(e["id"], e["cell"]): e["hits"] for e in events}
            self.assertEqual(len(pairs), 64)
            for (q, cell), hits in pairs.items():
                self.assertEqual(hits, pairs[q, cell[0] + "0"])

    def test_retrieval_localizes_the_route_loss(self):
        rows = replay.run("candidate")["events"]
        hit = {r["cell"]: r["hits"][0] for r in rows if r["id"] == "SW-02"}
        self.assertEqual(hit, {"00": "s02", "01": "s02", "10": "s01", "11": "s01"})

    def test_reader_localizes_clock_gain(self):
        rows = replay.run("candidate")["events"]
        clock = {r["cell"]: r["answer"] for r in rows if r["id"] == "EN-01"}
        self.assertEqual(
            clock, {"00": "07:45", "01": "08:10", "10": "07:45", "11": "08:10"}
        )

    def test_perturbed_route_names_and_numbers(self):
        docs = [("a", "sw", "Kaskazi 3"), ("b", "sw", "Kaskazi 7")]
        for mode in ("protect", "base"):
            self.assertEqual(replay.retrieve("Kaskazi 7", "sw", docs, mode)[0], "b")
        self.assertEqual(replay.retrieve("Kaskazi 7", "sw", docs, "strip")[0], "a")

    def test_tie_break_is_invariant_to_input_order(self):
        q = replay.fixture("questions")
        docs = replay.fixture("timetables")
        self.assertEqual(
            replay.predict("candidate", q, docs),
            replay.predict("candidate", q, docs[::-1]),
        )

    def test_abstention_has_no_fabricated_source(self):
        for e in replay.run("candidate")["events"]:
            if e["id"] in {"EN-07", "SW-08"}:
                self.assertIsNone(e["answer"])
                self.assertIsNone(e["citation"])

    def test_right_time_wrong_source_is_wrong(self):
        rows = replay.run("repair")["events"]
        item = next(r for r in rows if r["id"] == "SW-02" and r["cell"] == "11")
        self.assertEqual(item["answer"], "06:40")
        item["citation"] = "s01"
        report = replay.summarize(
            rows, replay.fixture("questions"), replay.fixture("gold")
        )
        self.assertEqual(report["decision"], "BLOCK_FIXTURE")
        self.assertEqual(report["counts"]["sw"]["11"], 7)

    def test_unfamiliar_variant_rejected(self):
        with self.assertRaises(ValueError):
            replay.run("unknown")


class Challenges(unittest.TestCase):
    def setUp(self):
        self.report = replay.run("candidate")

    def test_missing_event_fails_both_implementations(self):
        self.report["events"].pop()
        with self.assertRaisesRegex(ValueError, "incomplete"):
            replay.summarize(
                self.report["events"],
                replay.fixture("questions"),
                replay.fixture("gold"),
            )
        with self.assertRaisesRegex(ValueError, "missing paired"):
            audit.audit(self.report, "candidate")

    def test_duplicate_cannot_replace_a_missing_event(self):
        self.report["events"][-1] = self.report["events"][0]
        with self.assertRaises(sqlite3.IntegrityError):
            audit.audit(self.report, "candidate")

    def test_independent_audit_ignores_row_order(self):
        random.Random(72).shuffle(self.report["events"])
        self.assertEqual(audit.audit(self.report, "candidate"), "BLOCK_FIXTURE")

    def test_reject_forged_improvement(self):
        self.report["counts"]["sw"]["11"] = 8
        with self.assertRaisesRegex(ValueError, "SQL disagrees"):
            audit.audit(self.report, "candidate")

    def test_reject_forged_verdict(self):
        self.report["decision"] = "PASS_FIXTURE"
        with self.assertRaisesRegex(ValueError, "wrong decision"):
            audit.audit(self.report, "candidate")

    def test_reject_wrong_citation_even_with_correct_time(self):
        self.report["events"][0]["citation"] = "e03"
        with self.assertRaisesRegex(ValueError, "unbacked"):
            audit.audit(self.report, "candidate")

    def test_reject_changed_reader_context(self):
        self.report["events"][1]["hits"][1] = "e08"
        with self.assertRaisesRegex(ValueError, "reader context"):
            audit.audit(self.report, "candidate")

    def test_reject_wrong_input_digest(self):
        self.report["fixture_sha256"] = "0" * 64
        with self.assertRaisesRegex(ValueError, "stale input"):
            audit.audit(self.report, "candidate")

    def test_reject_duplicate_json_key(self):
        with self.assertRaisesRegex(ValueError, "duplicate JSON key"):
            json.loads(
                '{"answer":null,"answer":"08:10"}', object_pairs_hook=audit.unique
            )

    def test_broken_evidence_is_not_an_expected_block(self):
        with tempfile.TemporaryDirectory(dir=replay.ROOT) as temp:
            file = Path(temp) / "broken.json"
            self.report["events"].pop()
            file.write_text(json.dumps(self.report))
            check = subprocess.run(
                [sys.executable, "-m", "kipimo.audit", "candidate", str(file)],
                cwd=replay.ROOT,
                capture_output=True,
                check=False,
                text=True,
                timeout=10,
            )
            self.assertEqual(check.returncode, 3)
            self.assertIn("missing paired", check.stderr)


if __name__ == "__main__":
    unittest.main()
