"""One password for the house, long sessions and a limit on wrong guesses."""

import hashlib
import hmac
import secrets
import sqlite3
import time
from collections import defaultdict, deque

from .config import SESSION_SECONDS
from .db import get_setting, set_setting

MIN_PASSWORD = 8
WINDOW_SECONDS = 15 * 60
MAX_FAILURES = 8
MAX_FAILURES_EVERYONE = 60  # against many addresses guessing together


def _scrypt(password: str, salt: bytes) -> bytes:
    return hashlib.scrypt(password.encode(), salt=salt, n=2**15, r=8, p=1, maxmem=64 * 1024 * 1024)


def set_password(db: sqlite3.Connection, password: str) -> None:
    if len(password) < MIN_PASSWORD:
        raise ValueError(f"Use pelo menos {MIN_PASSWORD} caracteres.")
    salt = secrets.token_bytes(16)
    set_setting(db, "password", f"{salt.hex()}:{_scrypt(password, salt).hex()}")
    with db:
        db.execute("DELETE FROM sessions")  # a new password signs everyone out


def check_password(db: sqlite3.Connection, password: str) -> bool:
    stored = get_setting(db, "password")
    if stored is None:
        return False
    salt, expected = (bytes.fromhex(part) for part in stored.split(":"))
    return hmac.compare_digest(_scrypt(password, salt), expected)


def _hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def new_session(db: sqlite3.Connection) -> str:
    token = secrets.token_urlsafe(32)
    now = int(time.time())
    with db:
        db.execute("DELETE FROM sessions WHERE expires_at < ?", (now,))
        db.execute("INSERT INTO sessions VALUES (?, ?)", (_hash(token), now + SESSION_SECONDS))
    return token


def valid_session(db: sqlite3.Connection, token: str) -> bool:
    row = db.execute("SELECT 1 FROM sessions WHERE token_hash = ? AND expires_at > ?", (_hash(token), int(time.time())))
    return row.fetchone() is not None


def end_session(db: sqlite3.Connection, token: str) -> None:
    with db:
        db.execute("DELETE FROM sessions WHERE token_hash = ?", (_hash(token),))


class Attempts:
    """Wrong passwords in the last 15 minutes, by address and overall."""

    def __init__(self):
        self._failures: dict[str, deque[float]] = defaultdict(deque)

    def _count(self, key: str, now: float) -> int:
        times = self._failures[key]
        while times and now - times[0] > WINDOW_SECONDS:
            times.popleft()
        if not times:
            del self._failures[key]
        return len(times)

    def blocked(self, address: str) -> bool:
        now = time.monotonic()
        return self._count(address, now) >= MAX_FAILURES or self._count("*", now) >= MAX_FAILURES_EVERYONE

    def failed(self, address: str) -> None:
        now = time.monotonic()
        self._failures[address].append(now)
        self._failures["*"].append(now)
        for key in list(self._failures):
            self._count(key, now)

    def clear(self, address: str) -> None:
        self._failures.pop(address, None)
