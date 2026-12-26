import unittest
from datetime import date, datetime

from air import tracker
from air.config import TZ
from air.db import connect
from air.history import history, start_of
from air.tracker import Reading

from .helpers import at


class HistoryTest(unittest.TestCase):
    def setUp(self):
        self.db = connect(":memory:")
        self.addCleanup(self.db.close)

    def run_air(self, start: str, minutes: int):
        ts = at(start)
        tracker.record(self.db, Reading(ts=ts - 60, is_on=False))
        for i in range(minutes):
            tracker.record(self.db, Reading(ts=ts + i * 60, is_on=True, mode=2))
        tracker.record(self.db, Reading(ts=ts + minutes * 60, is_on=False))

    def get(self, period, day, now):
        return history(self.db, period, date.fromisoformat(day), datetime.fromisoformat(now).replace(tzinfo=TZ))

    def test_bars_add_up_to_the_total_in_every_period(self):
        self.db.execute("INSERT INTO prices VALUES ('2026-12-20', 1.5)")
        for start, minutes in (("2026-11-30T22:30", 180), ("2026-12-19T23:15", 95), ("2026-12-25T08:10", 47)):
            self.run_air(start, minutes)
        for period in ("day", "week", "month", "year"):
            result = self.get(period, "2026-12-19", "2026-12-26T12:00")
            for key in ("seconds", "kwh", "cost"):
                self.assertAlmostEqual(sum(b[key] for b in result["bars"]), result["total"][key], places=2)
            self.assertGreater(result["total"]["cost"], 0)
            self.assertTrue(result["estimated"])

    def test_shape_of_each_period(self):
        self.run_air("2026-12-26T09:00", 60)
        sizes = {p: len(self.get(p, "2026-12-26", "2026-12-26T12:00")["bars"]) for p in ("day", "week", "month", "year")}
        self.assertEqual(sizes, {"day": 24, "week": 7, "month": 31, "year": 12})
        self.assertEqual(start_of("week", date(2026, 12, 26)), date(2026, 12, 20))
        self.assertEqual(start_of("week", date(2026, 12, 27)), date(2026, 12, 27))

    def test_running_period_is_compared_up_to_the_same_point(self):
        self.run_air("2026-12-25T09:00", 60)
        self.run_air("2026-12-25T18:00", 300)
        self.run_air("2026-12-26T09:00", 90)
        compare = self.get("day", "2026-12-26", "2026-12-26T12:00")["compare"]
        self.assertEqual((compare["cost"], compare["partial"]), (50, True))

    def test_no_comparison_without_earlier_data(self):
        self.run_air("2026-12-26T09:00", 60)
        result = self.get("month", "2026-12-26", "2026-12-26T12:00")
        self.assertEqual(result["compare"], {"reason": "no_data"})
        self.assertFalse(result["hasPrevious"])
        self.assertIsNone(result["forecast"])

    def test_forecast_projects_only_the_days_left(self):
        for day in range(22, 27):
            self.run_air(f"2026-12-{day}T09:00", 60)
        result = self.get("month", "2026-12-26", "2026-12-27T00:00")
        self.assertAlmostEqual(result["forecast"], 1.408 * 10, places=3)  # 5 days recorded, 5 to go

    def test_use_across_midnight_is_listed_on_the_day_it_started(self):
        self.run_air("2026-12-25T23:00", 120)
        first, second = (self.get("day", d, "2026-12-26T12:00") for d in ("2026-12-25", "2026-12-26"))
        self.assertEqual((len(first["uses"]), len(second["uses"])), (1, 0))
        self.assertEqual((first["total"]["seconds"], second["total"]["seconds"]), (3600, 3600))

    def test_empty_history_and_future_dates(self):
        result = self.get("year", "2030-01-01", "2026-12-26T12:00")
        self.assertEqual((result["start"], result["current"], result["total"]["cost"]), ("2026-01-01", True, 0))
        with self.assertRaises(ValueError):
            self.get("decade", "2026-12-26", "2026-12-26T12:00")
