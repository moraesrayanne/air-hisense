import logging
import tempfile
import time
import unittest
from datetime import date, timedelta
from pathlib import Path

from aiohttp.test_utils import TestClient, TestServer

from air import auth
from air.backup import backup
from air.controller import Controller
from air.db import connect
from air.web import COOKIE, make_app

from .helpers import FakeUnit

PASSWORD = "uma senha boa"


class WebTest(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        logging.disable(logging.CRITICAL)
        self.addCleanup(logging.disable, logging.NOTSET)
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.files = Path(folder.name)
        (self.files / "assets").mkdir()
        (self.files / "index.html").write_text("<p>app</p>")
        (self.files / "assets" / "a-1.js").write_text("1")
        (self.files.parent / "secret.txt").touch()
        self.db = connect(":memory:")
        self.addCleanup(self.db.close)
        auth.set_password(self.db, PASSWORD)
        self.unit = FakeUnit(time.time())
        self.controller = Controller(self.db, self.unit)
        await self.controller.poll()
        self.client = TestClient(TestServer(make_app(self.db, self.controller, self.files)))
        await self.client.start_server()
        self.addAsyncCleanup(self.client.close)
        self.cookie = {}

    async def ask(self, method, path, data=None, **headers):
        response = await self.client.request(method, path, json=data, headers={**self.cookie, **headers})
        return response.status, await response.json()

    async def login(self):
        response = await self.client.post("/api/login", json={"password": PASSWORD})
        self.assertEqual(response.status, 200)
        morsel = response.cookies[COOKIE]
        self.cookie = {"Cookie": f"{COOKIE}={morsel.value}"}
        return morsel

    async def test_nothing_works_without_the_password(self):
        for route in self.client.server.app.router.routes():
            path = route.resource.canonical
            if route.method != "HEAD" and path.startswith("/api/") and path not in ("/api/login", "/api/health"):
                status, data = await self.ask(route.method, path, {})
                self.assertEqual((status, set(data)), (401, {"error"}), path)
        self.assertEqual(self.unit.sent, [])

    async def test_session_cookie(self):
        morsel = await self.login()
        self.assertTrue(morsel["secure"] and morsel["httponly"])
        self.assertEqual((morsel["samesite"], morsel["max-age"], morsel["path"]), ("Lax", str(180 * 86400), "/"))
        self.assertEqual((await self.ask("GET", "/api/state"))[0], 200)
        await self.ask("POST", "/api/logout")
        self.assertEqual((await self.ask("GET", "/api/state"))[0], 401)

    async def test_new_password_signs_everyone_out(self):
        await self.login()
        auth.set_password(self.db, "outra senha boa")
        self.assertEqual((await self.ask("GET", "/api/state"))[0], 401)

    async def test_eight_mistakes_block_that_address(self):
        for _ in range(8):
            self.assertEqual((await self.ask("POST", "/api/login", {"password": "x"}, **{"X-Forwarded-For": "9.9.9.9, 1.1.1.1"}))[0], 401)
        right = {"password": PASSWORD}
        self.assertEqual((await self.ask("POST", "/api/login", right, **{"X-Forwarded-For": "8.8.8.8, 1.1.1.1"}))[0], 429)
        self.assertEqual((await self.ask("POST", "/api/login", right, **{"X-Forwarded-For": "2.2.2.2"}))[0], 200)

    async def test_other_sites_cannot_send_commands(self):
        await self.login()
        self.assertEqual((await self.ask("POST", "/api/command", {"on": False}, Origin="https://evil.example"))[0], 403)
        response = await self.client.post("/api/command", data='{"on": false}', headers={**self.cookie, "Content-Type": "text/plain"})
        self.assertEqual(response.status, 400)
        self.assertEqual(self.unit.sent, [])

    async def test_commands_and_timer(self):
        await self.login()
        status, state = await self.ask("POST", "/api/command", {"temp": 22})
        self.assertEqual((status, state["temp"], state["pending"]), (200, 22, True))
        self.assertEqual((await self.ask("POST", "/api/command", {"temp": 99}))[0], 400)
        state = (await self.ask("POST", "/api/timer", {"minutes": 30}))[1]
        self.assertAlmostEqual(state["timer"]["offAt"], time.time() + 1800, delta=3)
        self.assertEqual((await self.ask("POST", "/api/timer", {"time": "25:00"}))[0], 400)
        state = (await self.ask("POST", "/api/timer", {"time": "03:15"}))[1]
        self.assertGreater(state["timer"]["offAt"], time.time())
        self.assertIsNone((await self.ask("DELETE", "/api/timer"))[1]["timer"])
        self.unit.reachable = False
        status, data = await self.ask("POST", "/api/command", {"on": False})
        self.assertEqual((status, data["error"]), (502, "O ConnectLife não respondeu."))

    async def test_room_and_settings(self):
        await self.login()
        self.assertEqual((await self.ask("POST", "/api/room", {"room": "Escritório 1"}))[1]["use"]["room"], "Escritório 1")
        self.assertEqual((await self.ask("POST", "/api/room", {"room": "Cozinha"}))[0], 400)
        tomorrow = (date.today() + timedelta(days=2)).isoformat()
        settings = (await self.ask("POST", "/api/settings", {"price": 1.4, "priceFrom": tomorrow}))[1]["settings"]
        self.assertEqual((settings["price"], settings["nextPrice"]["price"], settings["limit"]), (1.28, 1.4, 250))
        self.assertEqual((await self.ask("POST", "/api/settings", {"limit": 300}))[1]["settings"]["limit"], 300)
        for bad in ({"price": 0, "priceFrom": tomorrow}, {"price": 1}, {"limit": "9"}, {"limit": True}):
            self.assertEqual((await self.ask("POST", "/api/settings", bad))[0], 400)

    async def test_history_route(self):
        await self.login()
        self.assertEqual((await self.ask("GET", "/api/history?period=day"))[0], 200)
        for bad in ("period=x", "date=ontem", "date=0001-01-01"):
            self.assertEqual((await self.ask("GET", f"/api/history?{bad}"))[0], 400)

    async def test_files(self):
        response = await self.client.get("/")
        self.assertIn("default-src 'none'", response.headers["Content-Security-Policy"])
        self.assertEqual(response.headers["Cache-Control"], "no-cache")
        self.assertIn("immutable", (await self.client.get("/assets/a-1.js")).headers["Cache-Control"])
        for path in ("/assets/..%2F..%2Fsecret.txt", "/nope", "/api/nope"):
            self.assertIn((await self.client.get(path)).status, (401, 403, 404), path)

    def test_backup_keeps_two_weeks(self):
        for i in range(1, 20):
            (self.files / f"air-2020-01-{i:02d}.db").touch()
        copy = backup(self.db, self.files)
        self.assertEqual(len(list(self.files.glob("air-*.db"))), 14)
        saved = connect(copy)
        self.addCleanup(saved.close)
        self.assertEqual(saved.execute("SELECT COUNT(*) FROM readings").fetchone()[0], 1)
