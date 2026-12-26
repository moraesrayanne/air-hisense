import logging
import unittest

from air import tracker
from air.cloud import LoginRefused
from air.controller import CommandError, Controller, parse_command
from air.db import connect

from .helpers import FakeUnit, at


class ControllerTest(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        logging.disable(logging.CRITICAL)
        self.addCleanup(logging.disable, logging.NOTSET)
        self.db = connect(":memory:")
        self.addCleanup(self.db.close)
        self.unit = FakeUnit(at("2026-12-26T22:00"))
        self.air = Controller(self.db, self.unit, self.unit.clock)

    async def advance(self, seconds: int):
        """Run the loop as the server does, jumping from one due moment to the next."""
        end = self.unit.now + seconds
        while True:
            due = await self.air.tick()
            if due > end:
                break
            self.unit.now = max(due, self.unit.now + 0.2)
        self.unit.now = end

    async def test_reads_once_a_minute(self):
        await self.advance(600)
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM readings").fetchone()[0], 11)

    async def test_command_shows_at_once_and_is_confirmed(self):
        await self.advance(1)
        await self.air.command({"temp": 23})
        self.assertEqual(self.air.values()["temp"], 23)
        self.assertIsNotNone(self.air.pending)
        await self.advance(13)
        self.assertIsNone(self.air.pending)
        self.assertEqual((self.air.values()["temp"], self.air.notice), (23, None))

    async def test_ignored_command_goes_back_and_explains(self):
        await self.advance(1)
        self.unit.obeys = False
        await self.air.command({"on": False})
        self.assertEqual(self.air.values()["on"], 0)
        await self.advance(50)
        self.assertEqual(self.air.values()["on"], 1)
        self.assertEqual(self.air.notice.text, "O ar não respondeu e continua ligado")
        self.assertEqual(self.air.notice.retry, {"on": False})

    async def test_unreachable_cloud_refuses_the_command(self):
        await self.advance(1)
        self.unit.reachable = False
        with self.assertRaises(CommandError):
            await self.air.command({"on": False})
        self.assertIsNone(self.air.pending)
        await self.advance(600)
        self.assertFalse(self.air.online)
        with self.assertRaisesRegex(CommandError, "Sem conexão"):
            await self.air.command({"on": False})

    async def test_changes_made_while_off_go_with_turn_on(self):
        self.unit.status["is_on"] = False
        await self.advance(1)
        await self.air.command({"temp": 22})
        await self.air.command({"fan": "low"})
        self.assertEqual((self.unit.sent, self.air.values()["temp"]), ([], 22))
        await self.air.command({"on": True})
        self.assertEqual(self.unit.sent, [{"t_temp": 22, "t_fan_speed": 2, "t_power": 1}])

    async def test_choices_lost_on_turn_on_are_sent_again(self):
        self.unit.status["is_on"] = False
        await self.advance(1)
        await self.air.command({"temp": 22})
        await self.air.command({"on": True})
        self.unit.status["target_temp"] = 26  # it woke up with its own temperature
        await self.advance(60)
        self.assertEqual(self.unit.sent[-1], {"t_temp": 22})
        self.assertEqual((self.air.values()["temp"], self.air.notice), (22, None))

    async def test_quick_cooling_brings_the_old_choices_back(self):
        await self.advance(1)
        await self.air.command({"quick": True})
        self.assertEqual(self.unit.sent[-1], {"t_super": 1})
        await self.advance(200)
        self.assertEqual((self.air.values()["temp"], self.air.values()["fan"]), (16, 4))
        await self.air.command({"quick": False})
        self.assertEqual(self.unit.sent[-1], {"t_temp": 26, "t_fan_speed": 0, "t_super": 0})
        await self.advance(200)
        self.assertEqual((self.air.values()["quick"], self.air.values()["temp"], self.air.notice), (0, 26, None))

    async def test_new_temperature_leaves_quick_cooling(self):
        await self.advance(1)
        await self.air.command({"quick": True})
        await self.air.command({"temp": 24})
        self.assertEqual(self.unit.sent[-1], {"t_temp": 24, "t_fan_speed": 0, "t_super": 0})

    async def test_turning_off_in_quick_cooling_forgets_it_for_the_next_time(self):
        await self.advance(1)
        await self.air.command({"quick": True})
        await self.advance(60)
        await self.air.command({"on": False})
        await self.advance(60)
        self.assertEqual((self.air.values()["temp"], self.air.values()["quick"]), (26, 0))
        await self.air.command({"on": True})
        self.assertEqual(self.unit.sent[-1], {"t_temp": 26, "t_fan_speed": 0, "t_super": 0, "t_power": 1})

    async def test_timer_turns_off_and_closes_the_use(self):
        await self.advance(1)
        self.air.set_timer(int(self.unit.now) + 1800, 30)
        await self.advance(1790)
        self.assertEqual(self.unit.sent, [])
        await self.advance(60)
        self.assertEqual(self.unit.sent, [{"t_power": 0}])
        self.assertIsNone(self.air.timer)
        self.assertIsNone(tracker.open_use(self.db))

    async def test_timer_survives_a_restart_and_an_outage(self):
        await self.advance(1)
        self.air.set_timer(int(self.unit.now) + 1800, 30)
        self.air = Controller(self.db, self.unit, self.unit.clock)
        self.unit.reachable = False
        await self.advance(3600)
        self.unit.reachable = True
        await self.advance(180)
        self.assertFalse(self.unit.status["is_on"])
        self.assertIsNone(self.air.timer)

    async def test_timer_tries_again_when_ignored(self):
        await self.advance(1)
        self.unit.obeys = False
        self.air.set_timer(int(self.unit.now) + 60, 1)
        await self.advance(300)
        self.assertGreater(len(self.unit.sent), 2)
        self.unit.obeys = True
        await self.advance(120)
        self.assertIsNone(self.air.timer)

    async def test_timer_gives_up_with_a_warning(self):
        await self.advance(1)
        self.unit.obeys = False
        self.air.set_timer(int(self.unit.now) + 60, 1)
        await self.advance(3 * 3600)
        self.assertEqual(len(self.unit.sent), 60)
        self.assertEqual(self.air.notice.text, "O desligamento automático falhou")

    async def test_turning_off_by_hand_clears_the_timer(self):
        await self.advance(1)
        self.air.set_timer(int(self.unit.now) + 1800, 30)
        self.unit.status["is_on"] = False
        await self.advance(61)
        self.assertIsNone(self.air.timer)
        with self.assertRaises(CommandError):
            self.air.set_timer(int(self.unit.now) + 1800, 30)

    async def test_refused_login_waits_longer_each_time(self):
        self.unit.error = LoginRefused("x")
        times = []
        for _ in range(7):
            start = self.unit.now
            self.unit.now = await self.air.tick()
            times.append(round((self.unit.now - start) / 60))
        self.assertEqual(times, [5, 10, 20, 40, 60, 60, 60])

    async def test_long_outage_closes_the_use(self):
        await self.advance(300)
        self.unit.reachable = False
        await self.advance(900)
        self.assertIsNone(tracker.open_use(self.db))

    def test_only_known_commands(self):
        for bad in ({"temp": 15}, {"temp": 33}, {"temp": 22.5}, {"temp": True}, {"on": 1}, {"mode": "heat"},
                    {"t_power": 0}, {"on": True, "temp": 20}, {}, [], None, {"fan": []}):
            with self.assertRaises(ValueError, msg=str(bad)):
                parse_command(bad)
