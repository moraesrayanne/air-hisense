"""Totals, bars, comparison and forecast for a day, week, month or year."""

import sqlite3
from calendar import monthrange
from collections import defaultdict
from datetime import date, datetime, time, timedelta

from . import tracker
from .config import DEFAULT_LIMIT, TZ
from .db import get_setting

PERIODS = ("day", "week", "month", "year")
FORECAST_MIN_DAYS = 3
ZERO = (0.0, 0.0, 0.0, 0.0)  # seconds, kWh, cost, estimated seconds


def start_of(period: str, day: date) -> date:
    if period == "week":  # weeks start on Sunday
        return day - timedelta(days=(day.weekday() + 1) % 7)
    if period == "month":
        return day.replace(day=1)
    if period == "year":
        return day.replace(month=1, day=1)
    return day


def next_start(period: str, start: date) -> date:
    if period == "day":
        return start + timedelta(days=1)
    if period == "week":
        return start + timedelta(days=7)
    if period == "month":
        return (start + timedelta(days=32)).replace(day=1)
    return start.replace(year=start.year + 1)


def previous_start(period: str, start: date) -> date:
    return start_of(period, start - timedelta(days=1))


def same_point(period: str, start: date, previous: date, now: datetime) -> datetime:
    """The moment of the previous period that matches now."""
    if period in ("day", "week"):
        return datetime.combine(previous + (now.date() - start), now.time(), TZ)
    month = previous.month if period == "month" else now.month
    day = min(now.day, monthrange(previous.year, month)[1])
    return datetime.combine(date(previous.year, month, day), now.time(), TZ)


def _hours(db: sqlite3.Connection, start: date, end: date) -> dict[tuple[date, int], tuple]:
    prices = [(date.fromisoformat(p["valid_from"]), p["per_kwh"]) for p in db.execute("SELECT * FROM prices ORDER BY valid_from DESC")]
    rows = db.execute(
        "SELECT day, hour, SUM(seconds) s, SUM(kwh) k, SUM(estimated_seconds) e FROM use_hours"
        " WHERE day >= ? AND day < ? GROUP BY day, hour",
        (start.isoformat(), end.isoformat()),
    )
    hours = {}
    for row in rows:
        day = date.fromisoformat(row["day"])
        price = next((value for since, value in prices if since <= day), 0)
        hours[day, row["hour"]] = (row["s"], row["k"], row["k"] * price, row["e"])
    return hours


def _add(a: tuple, b: tuple, share: float = 1) -> tuple:
    return tuple(x + y * share for x, y in zip(a, b))


def _sum(values) -> tuple:
    total = ZERO
    for value in values:
        total = _add(total, value)
    return total


def _named(total: tuple) -> dict:
    return {"seconds": round(total[0]), "kwh": round(total[1], 4), "cost": round(total[2], 4)}


def data_start(db: sqlite3.Connection) -> date | None:
    first = db.execute("SELECT MIN(day) d FROM tracked_hours").fetchone()["d"]
    return date.fromisoformat(first) if first else None


def _compare(db, period, start, current, total, now, first) -> dict:
    previous = previous_start(period, start)
    if first is None or first > previous:
        return {"reason": "no_data"}
    cut = same_point(period, start, previous, now) if current else datetime.combine(start, time(), TZ)
    before = ZERO
    for (day, hour), value in _hours(db, previous, start).items():
        if (day, hour) < (cut.date(), cut.hour):
            before = _add(before, value)
        elif (day, hour) == (cut.date(), cut.hour):
            before = _add(before, value, (cut.minute * 60 + cut.second) / 3600)
    if before[0] == 0:
        return {"reason": "not_used", "partial": current}
    percent = [round((now_ / then - 1) * 100) if then else None for now_, then in zip(total, before)]
    return {"seconds": percent[0], "kwh": percent[1], "cost": percent[2], "partial": current}


def forecast(db: sqlite3.Connection, now: datetime) -> float | None:
    """Cost so far plus the average per tracked day for the days left in the month."""
    first, start = data_start(db), now.date().replace(day=1)
    if first is None:
        return None
    since = max(datetime.combine(start, time(), TZ), datetime.combine(first, time(), TZ))
    elapsed = (now - since) / timedelta(days=1)
    if elapsed < FORECAST_MIN_DAYS:
        return None
    end = next_start("month", start)
    cost = _sum(_hours(db, start, end).values())[2]
    return cost + cost / elapsed * ((datetime.combine(end, time(), TZ) - now) / timedelta(days=1))


def use_row(db: sqlite3.Connection, use: sqlite3.Row) -> dict:
    seconds, kwh, cost = tracker.use_totals(db, use["id"])
    return {
        "id": use["id"], "startedAt": use["started_at"], "endedAt": use["ended_at"], "room": use["room"],
        **_named((seconds, kwh, cost, 0)),
    }


def history(db: sqlite3.Connection, period: str, day: date, now: datetime) -> dict:
    if period not in PERIODS:
        raise ValueError("período inválido")
    today, first = now.date(), data_start(db)
    start = start_of(period, min(day, today))
    end = next_start(period, start)
    current = start <= today < end
    hours = _hours(db, start, end)
    total = _sum(hours.values())

    groups: dict = defaultdict(lambda: ZERO)
    for (d, h), value in hours.items():
        key = h if period == "day" else d.replace(day=1) if period == "year" else d
        groups[key] = _add(groups[key], value)
    if period == "day":
        keys, limit = list(range(24)), now.hour if current else 23
        known = [first is not None and first <= start and k <= limit for k in keys]
    else:
        step = "month" if period == "year" else "day"
        keys, key = [], start
        while key < end:
            keys.append(key)
            key = next_start(step, key)
        known = [first is not None and next_start(step, k) > first and k <= today for k in keys]
    bars = [
        {"key": k if period == "day" else k.isoformat(), "known": ok, **_named(groups[k] if k in groups else ZERO)}
        for k, ok in zip(keys, known)
    ]

    span = [int(datetime.combine(d, time(), TZ).timestamp()) for d in (start, end)]
    order = "ASC" if period == "day" else "DESC LIMIT 4"
    uses = db.execute(f"SELECT * FROM uses WHERE started_at >= ? AND started_at < ? ORDER BY started_at {order}", span)
    days_used = len({d for (d, _), value in hours.items() if value[0] > 0})
    return {
        "period": period, "start": start.isoformat(), "end": (end - timedelta(days=1)).isoformat(),
        "current": current, "hasPrevious": first is not None and first < start,
        "previous": previous_start(period, start).isoformat(), "next": None if current else end.isoformat(),
        "total": _named(total), "estimated": total[3] > 0, "bars": bars,
        "compare": _compare(db, period, start, current, total, now, first),
        "costPerHour": round(total[2] / total[0] * 3600, 4) if total[0] else None,
        "secondsPerUseDay": round(total[0] / days_used) if days_used else None,
        "forecast": forecast(db, now) if period == "month" and current else None,
        "limit": float(get_setting(db, "limit") or DEFAULT_LIMIT),
        "uses": [use_row(db, use) for use in uses.fetchall()],
    }
