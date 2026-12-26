"""SQLite storage. Times are UTC epoch seconds; days and hours are local (America/Sao_Paulo)."""

import sqlite3
from pathlib import Path

from .config import DEFAULT_PRICE, ROOMS

SCHEMA = """
CREATE TABLE IF NOT EXISTS readings (
    ts INTEGER PRIMARY KEY,
    is_on INTEGER NOT NULL,
    mode INTEGER,
    fan INTEGER,
    target_temp INTEGER,
    room_temp REAL,
    watts REAL NOT NULL,
    estimated INTEGER NOT NULL,
    faults TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS uses (
    id INTEGER PRIMARY KEY,
    started_at INTEGER NOT NULL,
    ended_at INTEGER,
    room TEXT NOT NULL,
    mode INTEGER,
    target_temp INTEGER,
    room_temp_start REAL,
    room_temp_end REAL
);
CREATE UNIQUE INDEX IF NOT EXISTS one_open_use ON uses ((ended_at IS NULL)) WHERE ended_at IS NULL;
CREATE TABLE IF NOT EXISTS use_hours (
    use_id INTEGER NOT NULL REFERENCES uses (id),
    day TEXT NOT NULL,
    hour INTEGER NOT NULL,
    seconds INTEGER NOT NULL,
    kwh REAL NOT NULL,
    estimated_seconds INTEGER NOT NULL,
    PRIMARY KEY (use_id, day, hour)
);
CREATE INDEX IF NOT EXISTS use_hours_by_day ON use_hours (day);
CREATE TABLE IF NOT EXISTS tracked_hours (
    day TEXT NOT NULL,
    hour INTEGER NOT NULL,
    seconds INTEGER NOT NULL,
    PRIMARY KEY (day, hour)
);
CREATE TABLE IF NOT EXISTS prices (
    valid_from TEXT PRIMARY KEY,
    per_kwh REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS sessions (
    token_hash TEXT PRIMARY KEY,
    expires_at INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS settings (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);
"""


def connect(path: Path | str) -> sqlite3.Connection:
    if str(path) != ":memory:":
        Path(path).parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(path, timeout=30)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA journal_mode = WAL")
    db.execute("PRAGMA foreign_keys = ON")
    with db:
        db.executescript(SCHEMA)
        db.execute("INSERT OR IGNORE INTO settings VALUES ('room', ?)", (ROOMS[0],))
        db.execute(
            "INSERT INTO prices SELECT '2000-01-01', ? WHERE NOT EXISTS (SELECT 1 FROM prices)", (DEFAULT_PRICE,)
        )
    return db


def get_setting(db: sqlite3.Connection, key: str) -> str | None:
    row = db.execute("SELECT value FROM settings WHERE key = ?", (key,)).fetchone()
    return row["value"] if row else None


def set_setting(db: sqlite3.Connection, key: str, value: str | None) -> None:
    with db:
        if value is None:
            db.execute("DELETE FROM settings WHERE key = ?", (key,))
        else:
            db.execute("INSERT OR REPLACE INTO settings VALUES (?, ?)", (key, value))
