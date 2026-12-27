"""Public contract tests. No model downloads, third-party packages or credentials."""

import math
import unittest
from concurrent.futures import CancelledError
from dataclasses import replace
from threading import Event

from research.agent import Answer, ScheduleAgent, assess, read
from research.assets import PROTOCOL
from research.batch import replay_batch
from research.decision import decide
from research.retrieval import BM25, fusion, metrics
from research.scenarios import dataset, family_names, validate


class SearchTests(unittest.TestCase):
    def test_hand_rank(self):
        index = BM25([("b", "a a"), ("a", "a b")])
        results = index.search("a")
        self.assertEqual([r[0] for r in results], ["b", "a"])
        self.assertAlmostEqual(results[0][1], math.log(3 / 2.5) * 4.4 / 3.2)

    def test_repeated_query_term(self):
        idx = BM25([("a", "Café"), ("b", "Kiswahili")])
        self.assertEqual(idx.search("CAFÉ café"), idx.search("café"))

    def test_empty_query(self):
        self.assertEqual(BM25([("a", "test")]).search(""), [])

    def test_denominator_includes_misses(self):
        r = metrics(["a", "b"], {"b", "absent"})
        self.assertEqual(r["recall20"], 0.5)
        self.assertAlmostEqual(r["ndcg10"], 1 / (1 + math.log2(3)))

    def test_tie_and_fusion(self):
        self.assertEqual(fusion(["b", "a"], ["a", "b"]), ["a", "b"])

    def test_duplicate_posting_rejected(self):
        with self.assertRaises(ValueError):
            metrics(["a", "a"], {"a"})

    def test_split_lock(self):
        split = dict(family_names())
        self.assertEqual(validate(split), 240)
        split["train"].append(split["evaluation"][0])
        with self.assertRaisesRegex(ValueError, "leakage"):
            validate(split)

    def test_matched_families(self):
        a, b = [dataset("evaluation", l)[0] for l in ("en", "sw")]
        self.assertEqual(
            [(q.family, q.route) for q in a], [(q.family, q.route) for q in b]
        )


class ScheduleTests(unittest.TestCase):
    def setUp(self):
        qs, self.docs, self.gold = dataset("tune", "sw")
        self.q = qs[0]
        self.qs = qs
        self.agent = ScheduleAgent(self.docs, {q.key: [q.key + "-r0"] for q in qs})

    def test_stale_route_refresh(self):
        result = self.agent.answer(self.q)
        self.assertEqual(len(result["actions"]), 2)
        self.assertTrue(
            assess(Answer(**result["answer"]), self.docs, self.gold[self.q.key])
        )

    def test_no_duplicate_execution(self):
        a = self.agent.answer(self.q)
        b = self.agent.answer(self.q)
        self.assertEqual(self.agent.calls, 2)
        self.assertEqual(a["answer"], b["answer"])
        self.assertTrue(all(x["cache_hit"] for x in b["actions"]))

    def test_retry_has_same_key(self):
        calls = self.agent.answer(self.q, "retry")["actions"]
        self.assertEqual(len(calls), 3)
        self.assertEqual(calls[0]["idempotency_key"], calls[1]["idempotency_key"])

    def test_timeout_bounded(self):
        trace = self.agent.answer(self.q, "timeout")
        self.assertEqual(len(trace["actions"]), 2)
        self.assertEqual(trace["answer"]["status"], "timeout")

    def test_conflict_and_empty(self):
        for mode in ("conflict", "empty"):
            ans = self.agent.answer(self.q, mode)["answer"]
            self.assertEqual(ans["status"], mode)
            self.assertIsNone(ans["citation"])

    def test_context_limit(self):
        self.agent.word_budget = 1
        self.assertEqual(self.agent.answer(self.q)["answer"]["status"], "budget")

    def test_step_limit(self):
        self.agent.limit = 1
        self.assertEqual(self.agent.answer(self.q)["answer"]["status"], "step_limit")

    def test_invalid_tool_argument(self):
        with self.assertRaises(ValueError):
            self.agent.answer(replace(self.q, route="invalid route"))

    def test_forged_span(self):
        doc = self.docs[self.q.key + "-r1"]
        a = read(doc)
        self.assertFalse(
            assess(replace(a, span=(1, 6)), self.docs, self.gold[self.q.key])
        )

    def test_ambiguous_abstains(self):
        q = self.qs[7]
        self.assertIsNone(self.gold[q.key][0])
        self.assertEqual(self.agent.answer(q)["answer"]["status"], "abstain")

    def test_no_fabricated_success_on_timeout(self):
        q = self.qs[7]
        self.assertFalse(
            assess(
                Answer(**self.agent.answer(q, "timeout")["answer"]),
                self.docs,
                self.gold[q.key],
            )
        )

    def test_batch_order(self):
        q = self.qs[:10]
        self.assertEqual(list(replay_batch(q + q, lambda x: x.key)), [x.key for x in q])

    def test_cancel(self):
        stop = Event()
        stop.set()
        with self.assertRaises(CancelledError):
            replay_batch(self.qs, lambda x: x, cancel=stop)

    def test_dedup_conflict(self):
        with self.assertRaises(ValueError):
            replay_batch([self.q, replace(self.q, text="new")], lambda q: q.key)


class Decisions(unittest.TestCase):
    def setUp(self):
        self.bounds = dict.fromkeys(PROTOCOL["metrics"], (0.0, 0.1))
        self.opts = {
            "power": 0.9,
            "families": 300,
            "reviewed": True,
            "verified": True,
            "p95_ms": 120,
        }

    def answer(self, **change):
        return decide(self.bounds, **{**self.opts, **change})

    def test_all_eligible(self):
        self.assertEqual(self.answer(), "PASS")

    def test_macro_cannot_mask_loss(self):
        self.bounds["sw_success"] = (-0.06, -0.03)
        self.assertEqual(self.answer(), "BLOCK")

    def test_equality(self):
        self.bounds["sw_success"] = (-0.02, 0.01)
        self.assertEqual(self.answer(), "PASS")

    def test_uncertainty(self):
        self.bounds["sw_success"] = (-0.04, 0.01)
        self.assertEqual(self.answer(), "HOLD")

    def test_missing_budget(self):
        self.assertEqual(self.answer(p95_ms=None), "HOLD")

    def test_always_abstain(self):
        self.bounds["sw_coverage"] = (-1, -1)
        self.assertEqual(self.answer(), "BLOCK")

    def test_unreviewed_and_low_power(self):
        for change in (
            {"reviewed": False},
            {"power": 0.3},
            {"families": 80},
            {"unstable": True},
        ):
            self.assertEqual(self.answer(**change), "HOLD")

    def test_invalid_before_block(self):
        self.assertEqual(self.answer(verified=False, critical=True), "INVALID")
        self.bounds["en_success"] = (0, float("nan"))
        self.assertEqual(self.answer(critical=True), "INVALID")

    def test_constraint(self):
        self.assertEqual(self.answer(p95_ms=251), "BLOCK")
