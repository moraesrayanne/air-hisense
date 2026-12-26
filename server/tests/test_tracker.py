import unittest
from datetime import datetime

from air import tracker
from air.config import TZ, parse_rooms
from air.db import connect
from air.tracker import Reading


def at(text: str) -> int:
    return int(datetime.fromisoformat(text).replace(tzinfo=TZ).timestamp())


class TrackerTest(unittest.TestCase):
    def setUp(self):
        self.db = connect(":memory:")
        self.addCleanup(self.db.close)

    def feed(self, start: str, minutes: int, on: bool = True, **fields) -> int:
        ts = at(start)
        for i in range(minutes):
            tracker.record(self.db, Reading(ts=ts + i * 60, is_on=on, **{"mode": 2, **fields}))
        return ts + minutes * 60

    def uses(self):
        return self.db.execute("SELECT * FROM uses ORDER BY id").fetchall()

    def test_thirty_minutes_on_is_one_use_of_thirty_minutes(self):
        self.feed("2026-12-26T09:55", 5, on=False)
        end = self.feed("2026-12-26T10:00", 30)
        tracker.record(self.db, Reading(ts=end, is_on=False))
        [use] = self.uses()
        seconds, kwh, cost = tracker.use_totals(self.db, use["id"])
        self.assertEqual((use["started_at"], use["ended_at"], seconds), (at("2026-12-26T10:00"), end, 1800))
        self.assertAlmostEqual(kwh, 0.55)
        self.assertAlmostEqual(cost, 0.704)

    def test_use_across_midnight_is_split_between_days(self):
        end = self.feed("2026-12-26T23:00", 120)
        tracker.record(self.db, Reading(ts=end, is_on=False))
        self.assertEqual(len(self.uses()), 1)
        rows = self.db.execute("SELECT day, SUM(seconds) s FROM use_hours GROUP BY day ORDER BY day").fetchall()
        self.assertEqual([tuple(r) for r in rows], [("2026-12-26", 3600), ("2026-12-27", 3600)])

    def test_short_gap_credits_three_minutes_and_keeps_the_use(self):
        self.feed("2026-12-26T10:00", 2)
        tracker.record(self.db, Reading(ts=at("2026-12-26T10:09"), is_on=True, mode=2))
        [use] = self.uses()
        self.assertIsNone(use["ended_at"])
        self.assertEqual(tracker.use_totals(self.db, use["id"])[0], 60 + 180)

    def test_long_gap_closes_the_use_without_counting_the_gap(self):
        self.feed("2026-12-26T10:00", 6)
        self.assertFalse(tracker.close_stale(self.db, at("2026-12-26T10:15")))
        tracker.record(self.db, Reading(ts=at("2026-12-26T10:16"), is_on=True, mode=2))
        first, second = self.uses()
        self.assertEqual(first["ended_at"], at("2026-12-26T10:05"))
        self.assertEqual(second["started_at"], at("2026-12-26T10:16"))
        self.assertEqual(tracker.use_totals(self.db, first["id"])[0], 300)
        self.assertEqual(tracker.use_totals(self.db, second["id"])[0], 0)

    def test_fan_mode_uses_the_fan_power(self):
        self.feed("2026-12-26T10:00", 61, mode=0)
        self.assertAlmostEqual(tracker.use_totals(self.db, 1)[1], 0.127)

    def test_room_change_moves_only_the_current_use(self):
        end = self.feed("2026-12-26T10:00", 5)
        tracker.record(self.db, Reading(ts=end, is_on=False))
        self.feed("2026-12-26T11:00", 5)
        tracker.set_room(self.db, "Escritório 1")
        self.assertEqual([u["room"] for u in self.uses()], ["Quarto", "Escritório 1"])
        with self.assertRaises(ValueError):
            tracker.set_room(self.db, "Cozinha")

    def test_room_chosen_while_off_applies_to_the_next_use(self):
        tracker.set_room(self.db, "Escritório 2")
        self.feed("2026-12-26T10:00", 2)
        self.assertEqual(self.uses()[0]["room"], "Escritório 2")

    def test_new_price_keeps_the_cost_of_earlier_days(self):
        end = self.feed("2026-12-26T23:00", 120)
        tracker.record(self.db, Reading(ts=end, is_on=False))
        self.db.execute("INSERT INTO prices VALUES ('2026-12-27', 2.0)")
        self.assertAlmostEqual(tracker.use_totals(self.db, 1)[2], 1.1 * 1.28 + 1.1 * 2)

    def test_repeated_or_older_reading_is_ignored(self):
        self.feed("2026-12-26T10:00", 3)
        tracker.record(self.db, Reading(ts=at("2026-12-26T10:01"), is_on=False))
        self.assertIsNone(self.uses()[0]["ended_at"])

    def test_rooms_accept_comma_or_semicolon(self):
        for text in ("Sala, Quarto 1,Quarto 2", "Sala; Quarto 1;Quarto 2;"):
            self.assertEqual(parse_rooms(text), ("Sala", "Quarto 1", "Quarto 2"))
        self.assertEqual(parse_rooms(" "), ("Quarto",))


if __name__ == "__main__":
    unittest.main()
