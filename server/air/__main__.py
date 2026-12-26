"""Command line: collect, status and room."""

import argparse
import asyncio
import logging
import sqlite3
import time
from datetime import datetime

from . import tracker
from .config import ROOMS, TZ, credentials, db_path
from .db import connect


def _duration(seconds: int) -> str:
    minutes = round(seconds / 60)
    return f"{minutes // 60} h {minutes % 60:02d}" if minutes >= 60 else f"{minutes} min"


def _decimal(value: float) -> str:
    return f"{value:.2f}".replace(".", ",")


def _clock(ts: int) -> str:
    return datetime.fromtimestamp(ts, TZ).strftime("%d/%m às %H:%M")


def status(db: sqlite3.Connection) -> str:
    last = tracker.last_reading(db)
    if last is None:
        return "Ainda não há nenhuma leitura."
    lines = [f"Última leitura: {_clock(last['ts'])} (há {_duration(int(time.time()) - last['ts'])})"]
    lines.append(f"Ar: {'ligado' if last['is_on'] else 'desligado'}, cômodo em {last['room_temp']:g} °C"
                 if last["room_temp"] is not None else f"Ar: {'ligado' if last['is_on'] else 'desligado'}")
    lines.append(f"Cômodo: {tracker.current_room(db)}")
    uses = db.execute("SELECT * FROM uses ORDER BY started_at DESC LIMIT 5").fetchall()
    lines.append("\nÚltimos usos:" if uses else "\nNenhum uso registrado ainda.")
    for use in uses:
        seconds, kwh, cost = tracker.use_totals(db, use["id"])
        end = _clock(use["ended_at"]) if use["ended_at"] else "agora"
        lines.append(
            f"  {_clock(use['started_at'])} até {end}: {_duration(seconds)}, "
            f"{_decimal(kwh)} kWh, R$ {_decimal(cost)} (estimado), {use['room']}"
        )
    return "\n".join(lines)


def match_room(text: str) -> str:
    found = [room for room in ROOMS if text.casefold() == room.casefold()]
    found = found or [room for room in ROOMS if text.casefold() in room.casefold()]
    if len(found) != 1:
        raise SystemExit(f"Escolha um cômodo: {', '.join(ROOMS)}")
    return found[0]


def main() -> None:
    parser = argparse.ArgumentParser(prog="air")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("collect", help="lê o ar a cada minuto")
    commands.add_parser("status", help="mostra a última leitura e os últimos usos")
    commands.add_parser("room", help="diz em qual cômodo o ar está").add_argument("name")
    args = parser.parse_args()

    if args.command == "collect":
        from .cloud import Cloud
        from .collector import Collector

        logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
        asyncio.run(Collector(connect(db_path()), Cloud(*credentials())).run())
    elif args.command == "status":
        print(status(connect(db_path())))
    else:
        db, room = connect(db_path()), match_room(args.name)
        tracker.set_room(db, room)
        print(f"{room}: vale para o uso atual inteiro." if tracker.open_use(db) else f"{room}: vale para o próximo uso.")


if __name__ == "__main__":
    main()
