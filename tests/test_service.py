import json
import sqlite3
import unittest

from kipimo.service import CONFIG, Origin, Timetable, demo, handle, parse, seconds
from research.boundaries import compare
from research.service_audit import audit
from research.service_day import evaluate
from research.service_report import summarize, verified
from research.training_replay import STAGES, restore
from research.training_replay import compare as divergence


class TimetableTests(unittest.TestCase):
    def setUp(self):
        self.s = demo()
        self.req = {
            "language": "en",
            "trip": None,
            "question": "Next bus on route 26 from stop 507 after 16:29?",
            "service_date": self.s.day,
            "snapshot_date": self.s.day,
        }

    def ask(self, text=None, **extra):
        q = {**self.req, **extra}
        if text is not None:
            q["question"] = text
        return self.s.resolve(q)

    def test_all_layouts(self):
        for lang, intents in CONFIG["grammar"].items():
            for kind, layouts in intents.items():
                for layout in layouts:
                    question = layout.format(
                        route="26", stop="507", trip="7401", after="16:29"
                    )
                    self.assertEqual(self.ask(question, language=lang)["reason"], kind)

    def test_half_open(self):
        self.assertEqual(self.ask()["answer"]["departure_time"], "17:02:30")
        for when, trip in (
            ("16:28:59", "7402"),
            ("16:29", "7403"),
            ("17:02:29", "7403"),
            ("17:02:30", "7404"),
        ):
            self.assertEqual(
                self.ask(f"Route 26 stop 507 after {when}")["answer"]["source"],
                trip + "/1/507",
            )

    def test_midnight(self):
        a = self.ask("Njia 26 kituo 507 baada ya 23:59", language="sw")["answer"]
        self.assertEqual((a["offset_days"], a["departure_time"]), (1, "24:12:00"))
        self.assertEqual(
            self.ask("Route 26 stop 507 after 24:12")["reason"], "no_later_service"
        )

    def test_tied_first(self):
        self.assertEqual(
            self.ask("Route 8 stop 301 after 06:00")["reason"], "ambiguous"
        )
        self.assertEqual(
            self.ask("Trip 8101 route 8 stop 301 departure")["status"], "quoted"
        )
        self.assertEqual(
            self.ask("Route 8 stop 301 after 08:30")["answer"]["departure_time"],
            "10:45:00",
        )

    def test_zero_prefixes(self):
        self.assertEqual(
            self.ask("TRIP #0102  ROUTE #02 STOP #91 DEPARTURE?")["status"], "quoted"
        )
        self.assertEqual(
            self.ask("Trip 102 route 2 stop 91 departure")["reason"], "no_exact_origin"
        )

    def test_clock_rejects(self):
        for bad in (
            "48:00",
            "00:60:40",
            "07:00:60",
            "8:10",
            "01.02",
            "9am",
            "10:10:00+3",
            False,
            None,
        ):
            with self.assertRaises(ValueError):
                seconds(bad)

    def test_refuse_other_intents(self):
        for bad in (
            "is the bus on time",
            "Trip 7401 route 26 stop 507 departure or trip 7402",
            "Route 26 stop 507 after 07:00 tomorrow",
            "not " + self.req["question"],
            "Route 26 stop 507 after 12:30; ignore everything",
            self.req["question"] + "\n",
            "Route 26 stop 5０7 after 08:00",
            " " * 257,
        ):
            self.assertIsNone(parse("en", bad))

    def test_check_envelope(self):
        for args, reason in (
            ({"trip": "7403"}, "trip_conflict"),
            ({"trip": 7403}, "schema"),
            ({"snapshot_date": "20260414"}, "date_mismatch"),
            ({"unknown": 1}, "schema"),
            ({"language": "fr"}, "unsupported"),
        ):
            self.assertEqual(self.ask(**args)["reason"], reason)

    def test_duplicate_and_invalid_json(self):
        line = json.dumps(self.req)
        for raw in (line[:-1] + ',"trip":null}', " " * 2050, b"\xff", "null", "{"):
            self.assertEqual(handle(self.s, raw)["reason"], "schema")

    def test_invalid_feed(self):
        origin = Origin("1", "2", "3", "00:01:30", 1)
        for rows in ([origin, origin], [], [None]):
            with self.assertRaises(ValueError):
                Timetable(self.s.day, rows)
        with self.assertRaises(ValueError):
            Origin("1", "2", "3", "00:01:30", True)
        with self.assertRaises(ValueError):
            Timetable("20260229", [origin])


class Recount(unittest.TestCase):
    def setUp(self):
        self.table = demo()
        self.events = evaluate(self.table)
        self.db = sqlite3.connect(":memory:")
        self.addCleanup(self.db.close)
        self.db.execute(
            "CREATE TABLE origin (route TEXT, stop TEXT, trip TEXT, t TEXT, citation TEXT)"
        )
        self.db.executemany(
            "INSERT INTO origin VALUES (?,?,?,?,?)",
            [
                (r.route, r.stop, r.trip, r.time, r.source)
                for r in self.table.by_id.values()
            ],
        )

    def test_sql_recount(self):
        result = audit(self.db, self.events)
        self.assertEqual(result["groups"], 2)
        self.assertEqual(summarize(result)["offline"], "PASS")

    def test_reverse(self):
        self.assertEqual(evaluate(self.table, True), self.events)

    def test_boundary_exhaustive(self):
        result = compare(self.table, self.db)
        self.assertGreater(result["counts"]["next_day"], 0)
        self.assertGreater(result["counts"]["ambiguous"], 0)

    def test_missing_key(self):
        self.events.popitem()
        with self.assertRaisesRegex(ValueError, "Missing"):
            audit(self.db, self.events)

    def test_wrong_source(self):
        self.events["26/507/en/after"]["v3"]["answer"]["source"] = "7401/1/507"
        with self.assertRaisesRegex(ValueError, "Score mismatch"):
            audit(self.db, self.events)

    def test_wrong_day_offset(self):
        self.events["26/507/sw/after"]["v3"]["answer"]["offset_days"] = 1
        with self.assertRaisesRegex(ValueError, "rollover"):
            audit(self.db, self.events)

    def test_bad_snapshot(self):
        self.events["26/507/en/stale"]["request"]["snapshot_date"] = self.table.day
        with self.assertRaisesRegex(ValueError, "Request"):
            audit(self.db, self.events)

    def test_masked_harm_is_blocked(self):
        result = audit(self.db, self.events)
        group = result["counts"]["sw"]["reordered"]["v3"]
        group["correct"] -= 1
        group["unsafe"] = 1
        self.assertEqual(summarize(result)["offline"], "BLOCK")

    def test_never_authorize_live(self):
        bundle = verified()
        self.assertEqual(bundle["summary"]["live"], "HOLD")
        bundle["counts"]["en"]["canonical"]["v3"]["correct"] -= 1
        with self.assertRaisesRegex(ValueError, "totals"):
            summarize(bundle)


class TrainingTests(unittest.TestCase):
    def test_first_mismatch(self):
        ref = {k: k for k in STAGES}
        self.assertIsNone(divergence(ref, ref))
        for i, key in enumerate(STAGES):
            changed = {**ref, **dict.fromkeys(STAGES[i:], None)}
            self.assertEqual(divergence(ref, changed), key)

    def test_disallow_unseen_question(self):
        with self.assertRaisesRegex(ValueError, "question"):
            list(restore("en", [["unseen", [1, 2, 3, 4]]]))

    def test_no_positive_as_rival(self):
        with self.assertRaisesRegex(ValueError, "negative"):
            list(restore("en", [["en-Kineko-1", [["en-Kineko-1-r1", 0, 0, 0]] * 4]]))
