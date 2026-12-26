"""Owns the conversation with the air conditioner: readings, commands and the automatic shutdown."""

import asyncio
import json
import logging
import sqlite3
import time
from collections.abc import Callable
from dataclasses import dataclass, field

from . import tracker
from .cloud import Cloud, CloudError, LoginRefused
from .config import (
    AUTH_WAIT_MAX_SECONDS, AUTH_WAIT_SECONDS, CONFIRM_AFTER_SECONDS, MAX_CREDIT_SECONDS, POLL_SECONDS,
    TIMER_MAX_ATTEMPTS, TIMER_RETRY_SECONDS,
)
from .db import get_setting, set_setting
from .tracker import Reading

log = logging.getLogger("air")

MODES = {"fan": 0, "cool": 2, "dry": 3, "auto": 4}
FANS = {"auto": 0, "low": 2, "mid": 3, "high": 4}
PROPERTIES = {
    "on": "t_power", "mode": "t_work_mode", "temp": "t_temp", "fan": "t_fan_speed",
    "swing": "t_up_down", "sleep": "t_sleep", "quick": "t_super",
}
QUICK_TEMP, QUICK_FAN = 16, FANS["high"]  # what the unit does by itself in quick cooling


class CommandError(Exception):
    """The command was not sent; the message is shown to the person."""


@dataclass
class Pending:
    values: dict[str, int]
    sent_at: float
    from_timer: bool = False
    resent: bool = False


@dataclass
class Notice:
    text: str
    retry: dict | None = field(default=None)


def parse_command(command: object) -> dict[str, int]:
    """Check a command from the app and translate it. Anything outside the spec is refused."""
    if not isinstance(command, dict) or len(command) != 1:
        raise ValueError("comando inválido")
    [(key, value)] = command.items()
    if key in ("on", "swing", "sleep", "quick") and isinstance(value, bool):
        return {key: int(value)}
    if key == "temp" and type(value) is int and 16 <= value <= 32:
        return {key: value}
    if key == "mode" and isinstance(value, str) and value in MODES:
        return {key: MODES[value]}
    if key == "fan" and isinstance(value, str) and value in FANS:
        return {key: FANS[value]}
    raise ValueError("comando inválido")


def values_of(reading: Reading) -> dict[str, int | None]:
    return {
        "on": int(reading.is_on), "mode": reading.mode, "temp": reading.target_temp, "fan": reading.fan,
        "swing": int(reading.swing), "sleep": int(reading.sleep), "quick": int(reading.quick),
    }


class Controller:
    def __init__(self, db: sqlite3.Connection, cloud: Cloud, clock: Callable[[], float] = time.time):
        self.db = db
        self.cloud = cloud
        self.clock = clock
        self.reading: Reading | None = None
        self.notice: Notice | None = None
        self.pending: Pending | None = None
        self.draft: dict[str, int] = {}  # changes made while off, sent together with "turn on"
        self._lock = asyncio.Lock()
        self._wake = asyncio.Event()
        self._poll_at = 0.0
        self._last_poll = 0.0
        self._auth_until = 0.0
        self._auth_wait = AUTH_WAIT_SECONDS
        self._last_error = ""
        self._was_on: bool | None = None

    # -- state ---------------------------------------------------------------

    @property
    def online(self) -> bool:
        return self.reading is not None and self.clock() - self.reading.ts <= MAX_CREDIT_SECONDS

    def values(self) -> dict[str, int | None]:
        """What the app should show: the last reading plus what was asked and not confirmed yet."""
        if self.reading is None:
            return dict.fromkeys(PROPERTIES)
        shown = values_of(self.reading)
        if not shown["on"]:
            shown.update(self.draft)
        if self.pending:
            shown.update(self.pending.values)
        return shown

    # -- automatic shutdown --------------------------------------------------

    @property
    def timer(self) -> dict | None:
        text = get_setting(self.db, "timer")
        return json.loads(text) if text else None

    def _save_timer(self, timer: dict | None) -> None:
        set_setting(self.db, "timer", json.dumps(timer) if timer else None)

    def set_timer(self, off_at: int, minutes: int | None) -> None:
        if not self.values()["on"]:
            raise CommandError("Ligue o ar antes de programar o desligamento.")
        self._save_timer({"off_at": off_at, "minutes": minutes, "attempts": 0, "next_try": off_at})
        self._wake.set()

    def clear_timer(self) -> None:
        self._save_timer(None)

    async def _fire_timer(self, timer: dict) -> None:
        if timer["attempts"] >= TIMER_MAX_ATTEMPTS:
            self.clear_timer()
            self.notice = Notice("O desligamento automático falhou", {"on": False})
            log.error("desligamento automático falhou")
            return
        timer.update(attempts=timer["attempts"] + 1, next_try=self.clock() + TIMER_RETRY_SECONDS)
        self._save_timer(timer)
        try:
            await self._send({"on": 0}, from_timer=True)
            log.info("desligamento automático enviado")
        except CommandError as error:
            log.warning("desligamento automático, tentativa %s: %s", timer["attempts"], error)

    # -- commands ------------------------------------------------------------

    async def command(self, command: object) -> None:
        change = parse_command(command)
        if not self.online:
            raise CommandError("Sem conexão com o ar.")
        now_on = self.values()["on"]
        if not now_on and change.get("on") != 1:
            if "quick" in change:
                raise CommandError("Ligue o ar antes de usar o resfriamento rápido.")
            if "on" not in change:
                self.draft.update(change)
            return
        if change.get("on") == 1:
            change = {**self.draft, **change}
        else:
            change = self._with_quick_cooling(change)
        await self._send(change)
        self.draft = {}
        if "on" in change:
            log.info("comando do app: %s", "ligar" if change["on"] else "desligar")

    def _with_quick_cooling(self, change: dict[str, int]) -> dict[str, int]:
        """Quick cooling moves the unit to 16 °C and high fan; leaving it brings the old choices back."""
        shown = self.values()
        saved = json.loads(get_setting(self.db, "before_quick") or "{}")
        if change.get("quick") == 1:
            if not shown["quick"]:
                before = {k: shown[k] for k in ("temp", "fan") if shown[k] is not None}
                set_setting(self.db, "before_quick", json.dumps(before))
            return {"quick": 1, "temp": QUICK_TEMP, "fan": QUICK_FAN}
        if shown["quick"] and change.keys() & {"quick", "temp", "fan", "mode"}:
            return {**saved, "quick": 0, **change}
        return change

    async def _send(self, change: dict[str, int], from_timer: bool = False) -> None:
        now = self.clock()
        if now < self._auth_until:
            raise CommandError("O ConnectLife recusou o login. Tente mais tarde.")
        # In quick cooling the unit picks temperature and fan by itself
        sent = {"quick": 1} if change.get("quick") == 1 else change  # it never comes with other choices
        try:
            async with self._lock:
                await self.cloud.send({PROPERTIES[k]: v for k, v in sent.items()})
        except LoginRefused as error:
            self._refused(error)
            raise CommandError("O ConnectLife recusou o login. Tente mais tarde.") from error
        except CloudError as error:
            log.warning("comando não enviado: %s", error)
            raise CommandError("O ConnectLife não respondeu.") from error
        now = self.clock()
        kept = self.pending.values if self.pending else {}
        self.pending = Pending({**kept, **change}, now, from_timer)
        self.notice = None
        self._poll_at = now + CONFIRM_AFTER_SECONDS[0]
        self._wake.set()

    # -- readings ------------------------------------------------------------

    def refresh(self) -> None:
        """The person asked to try again now. Never faster than every 15 s."""
        now = self.clock()
        if now >= self._auth_until:
            self._poll_at = min(self._poll_at, max(now, self._last_poll + 15))
            self._wake.set()

    def _refused(self, error: Exception) -> None:
        self._auth_until = self.clock() + self._auth_wait
        self._warn(f"login recusado, nova tentativa em {self._auth_wait // 60} min: {error}")
        self._auth_wait = min(self._auth_wait * 2, AUTH_WAIT_MAX_SECONDS)

    def _warn(self, message: str) -> None:
        if message != self._last_error:  # one line per problem, not one per minute
            log.warning(message)
            self._last_error = message

    async def poll(self) -> None:
        self._last_poll = self.clock()
        try:
            async with self._lock:
                reading = await self.cloud.read()
        except LoginRefused as error:
            self._refused(error)
        except CloudError as error:
            self._warn(f"sem leitura: {error}")
        else:
            self._auth_wait = AUTH_WAIT_SECONDS
            if self._last_error:
                log.info("leitura voltou ao normal")
                self._last_error = ""
            self._accept(reading)
        now = self.clock()
        if tracker.close_stale(self.db, int(now)):
            log.info("uso encerrado por falta de leitura")
            self._was_on = None
        await self._check_pending(now)
        self._schedule(now)

    def _accept(self, reading: Reading) -> None:
        self.reading = reading
        tracker.record(self.db, reading)
        if reading.is_on != self._was_on:
            log.info("ar %s (%s)", "ligado" if reading.is_on else "desligado", tracker.current_room(self.db))
            self._was_on = reading.is_on
        if reading.is_on:
            self.draft = {}
        turning_on = self.pending is not None and self.pending.values.get("on") == 1
        if not reading.is_on and not turning_on and self.timer:
            self.clear_timer()  # already off: nothing left to do
        saved = get_setting(self.db, "before_quick")
        if not reading.is_on and reading.quick and saved and not turning_on:
            # Turned off during quick cooling: next time it starts with the choices from before
            self.draft = {**json.loads(saved), "quick": 0, **self.draft}
            set_setting(self.db, "before_quick", None)
        if not reading.quick and self.pending is None:
            set_setting(self.db, "before_quick", None)

    async def _check_pending(self, now: float) -> None:
        pending = self.pending
        if pending is None:
            return
        fresh = self.reading is not None and self.reading.ts >= pending.sent_at
        missing = {}
        if fresh:
            actual = values_of(self.reading)
            missing = {k: v for k, v in pending.values.items() if actual[k] != v}
            if not missing:
                self.pending = None
                return
        if fresh and pending.values.get("on") == 1 and "on" not in missing and not pending.resent:
            # It turned on but did not take the other choices sent along: send them again, once.
            try:
                async with self._lock:
                    await self.cloud.send({PROPERTIES[k]: v for k, v in missing.items()})
            except CloudError as error:
                log.warning("ajustes não enviados depois de ligar: %s", error)
            self.pending = Pending(missing, self.clock(), resent=True)
            return
        if now - pending.sent_at >= CONFIRM_AFTER_SECONDS[-1]:
            self.pending = None
            if not pending.from_timer:  # the timer tries again by itself
                self.notice = self._failure(missing or pending.values)

    def _failure(self, missing: dict[str, int]) -> Notice:
        if "on" in missing:
            still = "desligado" if missing["on"] else "ligado"
            return Notice(f"O ar não respondeu e continua {still}", {"on": bool(missing["on"])})
        return Notice("O ar não aceitou a mudança")

    def _schedule(self, now: float) -> None:
        self._poll_at = max(now + POLL_SECONDS, self._auth_until)
        if self.pending and now >= self._auth_until:
            ahead = [self.pending.sent_at + s for s in CONFIRM_AFTER_SECONDS if self.pending.sent_at + s > now]
            self._poll_at = min(self._poll_at, *ahead) if ahead else now + 1

    async def tick(self) -> float:
        """Do what is due and return the time of the next thing to do."""
        now = self.clock()
        timer = self.timer
        if timer and now >= timer["next_try"] and self.online:
            await self._fire_timer(timer)
        if self.clock() >= self._poll_at:
            await self.poll()
        timer = self.timer
        if timer and self.online:
            return min(self._poll_at, timer["next_try"])
        return self._poll_at

    async def run(self) -> None:
        log.info("coleta iniciada, uma leitura a cada %s s", POLL_SECONDS)
        while True:
            try:
                next_at = await self.tick()
            except Exception:  # a surprise must not stop the history
                log.exception("erro inesperado")
                next_at = self._poll_at = self.clock() + POLL_SECONDS
            try:
                await asyncio.wait_for(self._wake.wait(), max(0.2, next_at - self.clock()))
            except TimeoutError:
                pass
            self._wake.clear()
