"""Turns minute-by-minute readings into uses, hours and kWh."""

import sqlite3
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import datetime

from .config import COOLING_WATTS, FAN_WATTS, GAP_SECONDS, MAX_CREDIT_SECONDS, MODE_FAN, ROOMS, TZ


@dataclass(frozen=True)
class Reading:
    ts: int
    is_on: bool
    mode: int | None = None
    fan: int | None = None
    target_temp: int | None = None
    room_temp: float | None = None
    faults: tuple[str, ...] = ()
    swing: bool = False
    sleep: bool = False
    quick: bool = False


def estimate_watts(reading: Reading) -> float:
    if not reading.is_on:
        return 0
    return FAN_WATTS if reading.mode == MODE_FAN else COOLING_WATTS


def split_by_hour(start: int, end: int) -> Iterator[tuple[str, int, int]]:
    """Yield (local day, local hour, seconds) for each clock hour touched by the span."""
    while start < end:
        stop = min(end, (start // 3600 + 1) * 3600)  # the time zone is a whole number of hours from UTC
        local = datetime.fromtimestamp(start, TZ)
        yield local.date().isoformat(), local.hour, stop - start
        start = stop


def open_use(db: sqlite3.Connection) -> sqlite3.Row | None:
    return db.execute("SELECT * FROM uses WHERE ended_at IS NULL").fetchone()


def last_reading(db: sqlite3.Connection) -> sqlite3.Row | None:
    return db.execute("SELECT * FROM readings ORDER BY ts DESC LIMIT 1").fetchone()


def _close(db: sqlite3.Connection, use_id: int, ended_at: int, room_temp: float | None) -> None:
    db.execute("UPDATE uses SET ended_at = ?, room_temp_end = ? WHERE id = ?", (ended_at, room_temp, use_id))


def close_stale(db: sqlite3.Connection, now: int) -> bool:
    """Close the current use at its last reading when readings stopped for too long."""
    use, last = open_use(db), last_reading(db)
    if use is None or last is None or now - last["ts"] <= GAP_SECONDS:
        return False
    with db:
        _close(db, use["id"], last["ts"], last["room_temp"])
    return True


def record(db: sqlite3.Connection, reading: Reading) -> None:
    """Store a reading and credit the time since the previous one."""
    close_stale(db, reading.ts)
    previous, use = last_reading(db), open_use(db)
    if previous is not None and reading.ts <= previous["ts"]:
        return  # the clock went back: keep what is already stored

    credited_until = None
    if previous is not None and reading.ts - previous["ts"] <= GAP_SECONDS:
        credited_until = min(reading.ts, previous["ts"] + MAX_CREDIT_SECONDS)

    with db:
        if credited_until is not None:
            for day, hour, seconds in split_by_hour(previous["ts"], credited_until):
                db.execute(
                    "INSERT INTO tracked_hours VALUES (?, ?, ?)"
                    " ON CONFLICT DO UPDATE SET seconds = seconds + excluded.seconds",
                    (day, hour, seconds),
                )
                if use is not None:  # the air was on during this span
                    db.execute(
                        "INSERT INTO use_hours VALUES (?, ?, ?, ?, ?, ?)"
                        " ON CONFLICT DO UPDATE SET seconds = seconds + excluded.seconds, kwh = kwh + excluded.kwh,"
                        " estimated_seconds = estimated_seconds + excluded.estimated_seconds",
                        (
                            use["id"], day, hour, seconds, previous["watts"] * seconds / 3_600_000,
                            seconds if previous["estimated"] else 0,
                        ),
                    )
        if reading.is_on and use is None:
            db.execute(
                "INSERT INTO uses (started_at, room, mode, target_temp, room_temp_start) VALUES (?, ?, ?, ?, ?)",
                (reading.ts, current_room(db), reading.mode, reading.target_temp, reading.room_temp),
            )
        elif not reading.is_on and use is not None:
            _close(db, use["id"], credited_until or reading.ts, reading.room_temp)
        db.execute(
            "INSERT INTO readings VALUES (?, ?, ?, ?, ?, ?, ?, 1, ?)",
            (
                reading.ts, reading.is_on, reading.mode, reading.fan, reading.target_temp, reading.room_temp,
                estimate_watts(reading), ",".join(reading.faults),
            ),
        )


def current_room(db: sqlite3.Connection) -> str:
    return db.execute("SELECT value FROM settings WHERE key = 'room'").fetchone()["value"]


def set_room(db: sqlite3.Connection, room: str) -> None:
    """Move the whole current use to the room, or set it for the next use when the air is off."""
    if room not in ROOMS:
        raise ValueError(f"Cômodo desconhecido: {room}")
    with db:
        db.execute("UPDATE settings SET value = ? WHERE key = 'room'", (room,))
        db.execute("UPDATE uses SET room = ? WHERE ended_at IS NULL", (room,))


def use_totals(db: sqlite3.Connection, use_id: int) -> tuple[int, float, float]:
    """Seconds on, kWh and cost of a use, with each day at the price it had."""
    row = db.execute(
        "SELECT COALESCE(SUM(seconds), 0) AS seconds, COALESCE(SUM(kwh), 0) AS kwh, COALESCE(SUM(kwh * ("
        " SELECT per_kwh FROM prices WHERE valid_from <= use_hours.day ORDER BY valid_from DESC LIMIT 1"
        ")), 0) AS cost FROM use_hours WHERE use_id = ?",
        (use_id,),
    ).fetchone()
    return row["seconds"], row["kwh"], row["cost"]
