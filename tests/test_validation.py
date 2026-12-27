import copy
import json
import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path

from research import review
from research.assets import ROOT
from research.departure import Departure, Resolver
from research.field_audit import MODELS, digest, qa_sql, transit_sql
from research.field_report import contrast, transit_decision
from research.field_transit import DAY, request


class ExternalQA(unittest.TestCase):
    def setUp(self):
        context = "Hii ni 東京."
        self.ref = {
            "id": "a",
            "title": "title",
            "context": context,
            "answers": {"answer_start": [7], "text": ["東京"]},
        }
        self.row = {
            "id": "a",
            "success": [1, 0, 1, 0],
            "cells": {
                c: {"source": digest(context), "span": [7, 9] if c[1] == "0" else None}
                for c in ("00", "01", "10", "11")
            },
        }

    def test_sql_unicode(self):
        self.assertEqual(qa_sql([self.ref], [self.row])["articles"], ["a"])

    def test_tamper(self):
        self.row["success"][1] = 1
        with self.assertRaisesRegex(ValueError, "score drift"):
            qa_sql([self.ref], [self.row])

    def test_bounds(self):
        self.row["cells"]["11"]["span"] = [5, 15]
        with self.assertRaisesRegex(ValueError, "support"):
            qa_sql([self.ref], [self.row])

    def test_reader_cannot_change_search(self):
        self.row["cells"]["01"]["source"] = None
        with self.assertRaisesRegex(ValueError, "retrieval"):
            qa_sql([self.ref], [self.row])

    def test_missing(self):
        del self.row["cells"]["11"]
        with self.assertRaisesRegex(ValueError, "missing cell"):
            qa_sql([self.ref], [self.row])

    def test_article_weights(self):
        # 3 wins on one title and one loss on another, title-weighted difference is zero.
        a = contrast(["111", "8"])
        self.assertEqual(a["delta"], 0.0)
        self.assertEqual([a["gains"], a["losses"]], [3, 1])
        self.assertEqual(a, contrast(["8", "111"]))


class TransitAudit(unittest.TestCase):
    def setUp(self):
        a, b = (
            Departure("101", "2", "5", "06:00", 1),
            Departure("102", "2", "5", "06:15", 1),
        )
        self.pair = (
            a.trip,
            b.trip,
            a.route,
            a.stop,
            a.time,
            a.source,
            b.time,
            b.source,
        )
        self.events = []
        guard = Resolver(DAY, [a, b])
        for lang in ("en", "sw"):
            for mode in ("clean", "stale", "missing", "swapped"):
                req = request(a, b, lang, mode)
                out = json.loads(guard.handle(json.dumps(req)))
                self.events.append(
                    {
                        "key": f"{lang}/101/{mode}",
                        "request": req,
                        "mode": mode,
                        "reason": out["reason"],
                        "answers": {m: copy.deepcopy(out["answer"]) for m in MODELS},
                        "score": dict.fromkeys(MODELS, "ok"),
                    }
                )

    def audit(self):
        with closing(sqlite3.connect(":memory:")) as db:
            db.executescript(
                "CREATE TABLE origin(trip_id,route_id); INSERT INTO origin VALUES ('101','2'),('102','2');"
            )
            return transit_sql(db, [self.pair], self.events)

    def test_known_good(self):
        self.assertEqual(self.audit()["sw"]["missing"]["guard"], {"ok": 1})

    def test_good_time_wrong_source(self):
        self.events[0]["answers"]["guard"]["citation"] = "102/1/5"
        with self.assertRaisesRegex(ValueError, "Unbacked"):
            self.audit()

    def test_forged_pass(self):
        self.events[1]["answers"]["guard"] = self.events[0]["answers"]["guard"]
        with self.assertRaisesRegex(ValueError, "score drift"):
            self.audit()

    def test_missing_row(self):
        self.events.pop()
        with self.assertRaisesRegex(ValueError, "duplicate departure"):
            self.audit()

    def test_duplicate_key(self):
        self.events[-1] = self.events[0]
        with self.assertRaisesRegex(ValueError, "duplicate departure"):
            self.audit()

    def test_swapped_input(self):
        self.events[3]["request"]["trip"] = "101"
        with self.assertRaisesRegex(ValueError, "archive design"):
            self.audit()


class DeploymentBoundary(unittest.TestCase):
    def setUp(self):
        b = json.loads((ROOT / "evidence/field.json").read_text())
        self.t, self.load = b["transit"], b["load"]

    def test_limits(self):
        result = transit_decision(self.t, self.load)
        self.assertEqual(result["ranker"]["decision"], "BLOCK")
        self.assertEqual(result["agent"]["decision"], "BLOCK")
        self.assertEqual(result["guard"]["decision"], "HOLD")

    def test_over_budget(self):
        self.load["rounds"][0].update(p95_ms=251, p99_ms=300)
        self.assertEqual(
            transit_decision(self.t, self.load)["guard"]["decision"], "BLOCK"
        )

    def test_load_and_count_shape(self):
        for bad in (True, -1, float("nan")):
            self.load["rounds"][0]["p95_ms"] = bad
            with self.assertRaises(ValueError):
                transit_decision(self.t, self.load)

    def test_no_hidden_failure(self):
        self.t["counts"]["sw"]["swapped"]["ranker"]["critical"] -= 1
        with self.assertRaisesRegex(ValueError, "denominator"):
            transit_decision(self.t, self.load)


class HumanReview(unittest.TestCase):
    def setUp(self):
        self.rows = {
            k: (k, DAY, "2", "33", "3", "05:00", "English " + k, "Kiswahili " + k)
            for k in ["a", "b"]
        }
        self.votes = {
            k: (*row, review.fingerprint(self.rows), "equivalent")
            for k, row in self.rows.items()
        }
        self.other = copy.deepcopy(self.votes)
        self.other["a"] = (*self.votes["a"][:-1], "ambiguous")
        self.users = [("one", self.votes), ("two", self.other)]

    def test_blinding(self):
        with tempfile.TemporaryDirectory() as tmp:
            review.make_ballot(Path(tmp), "slot", self.rows, self.rows)
            text = (Path(tmp) / "slot.csv").read_text()
            self.assertNotIn("equivalent", text)
            self.assertNotIn("model", text)
            with self.assertRaisesRegex(ValueError, "Blank"):
                review.read_csv(Path(tmp) / "slot.csv", review.BALLOT)

    def test_adjudicate_only_disagreements(self):
        first = review.assess(self.rows, self.users)
        self.assertEqual(first["unresolved"], 1)
        self.assertEqual(first["agreement"], 0.5)
        self.assertEqual(first["cohen_kappa"], 0)
        result = review.assess(
            self.rows, [*self.users, ("three", {"a": self.votes["a"]})]
        )
        self.assertEqual(result["unresolved"], 0)
        self.assertFalse(result["production_approval"])
        with self.assertRaisesRegex(ValueError, "extra vote"):
            review.assess(self.rows, [*self.users, ("three", self.votes)])

    def test_degenerate_kappa(self):
        self.assertIsNone(
            review.compare({"1": "equivalent"}, {"1": "equivalent"})["cohen_kappa"]
        )

    def test_identity_collision(self):
        with self.assertRaisesRegex(ValueError, "Distinct"):
            review.assess(self.rows, [self.users[0]] * 2)

    def test_tampered_row(self):
        self.rows["a"] = (*self.rows["a"][:-1], "change")
        with self.assertRaisesRegex(ValueError, "stale"):
            review.assess(self.rows, self.users)

    def test_blank_or_formula(self):
        for s in ("", "=cmd", " +text", "@text", "-3", "foo\nbar"):
            self.assertFalse(review.safe(s))

    def test_wrong_id(self):
        del self.other["b"]
        with self.assertRaisesRegex(ValueError, "Incomplete"):
            review.assess(self.rows, self.users)
