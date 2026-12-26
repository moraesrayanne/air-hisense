"""Reads the air conditioner every minute, forever."""

import asyncio
import logging
import sqlite3
import time

from . import tracker
from .cloud import Cloud, CloudError, LoginRefused
from .config import AUTH_WAIT_MAX_SECONDS, AUTH_WAIT_SECONDS, POLL_SECONDS

log = logging.getLogger("air")


class Collector:
    def __init__(self, db: sqlite3.Connection, cloud: Cloud):
        self.db = db
        self.cloud = cloud
        self._auth_wait = AUTH_WAIT_SECONDS
        self._was_on: bool | None = None
        self._last_error = ""

    async def step(self) -> int:
        """Take one reading and return how many seconds to wait before the next."""
        wait = POLL_SECONDS
        try:
            reading = await self.cloud.read()
        except LoginRefused as error:
            wait, self._auth_wait = self._auth_wait, min(self._auth_wait * 2, AUTH_WAIT_MAX_SECONDS)
            self._warn(f"login recusado, nova tentativa em {wait // 60} min: {error}")
        except CloudError as error:
            self._warn(f"sem leitura: {error}")
        else:
            self._auth_wait = AUTH_WAIT_SECONDS
            tracker.record(self.db, reading)
            if self._last_error:
                log.info("leitura voltou ao normal")
                self._last_error = ""
            if reading.is_on != self._was_on:
                log.info("ar %s (%s)", "ligado" if reading.is_on else "desligado", tracker.current_room(self.db))
                self._was_on = reading.is_on
            return wait
        if tracker.close_stale(self.db, int(time.time())):
            log.info("uso encerrado por falta de leitura")
            self._was_on = None
        return wait

    def _warn(self, message: str) -> None:
        if message != self._last_error:  # one line per problem, not one per minute
            log.warning(message)
            self._last_error = message

    async def run(self) -> None:
        log.info("coleta iniciada, uma leitura a cada %s s", POLL_SECONDS)
        while True:
            started = time.monotonic()
            wait = await self.step()
            await asyncio.sleep(max(1, wait - (time.monotonic() - started)))
