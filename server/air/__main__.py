"""Command line: serve, status, password and room."""

import argparse
import asyncio
import logging
import os
import sqlite3
import time
from datetime import datetime
from getpass import getpass
from pathlib import Path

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


def ask_password(db: sqlite3.Connection) -> None:
    from .auth import set_password

    password = getpass("Nova senha do app: ")
    if password != getpass("Repita a senha: "):
        raise SystemExit("As senhas são diferentes. Nada mudou.")
    try:
        set_password(db, password)
    except ValueError as problem:
        raise SystemExit(str(problem)) from None
    print("Senha criada. Quem estava conectado precisa entrar de novo.")


def main() -> None:
    parser = argparse.ArgumentParser(prog="air")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("serve", help="lê o ar a cada minuto e atende o app")
    commands.add_parser("status", help="mostra a última leitura e os últimos usos")
    commands.add_parser("password", help="cria ou troca a senha do app")
    commands.add_parser("room", help="diz em qual cômodo o ar está").add_argument("name")
    args = parser.parse_args()
    db = connect(db_path())

    if args.command == "serve":
        from .cloud import Cloud
        from .controller import Controller
        from .web import serve

        logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
        cloud = Cloud(*credentials(), os.environ.get("CONNECTLIFE_TEST_SERVER"))
        files = Path(os.environ.get("AIR_WEB", "../web/dist"))
        port = int(os.environ.get("AIR_PORT", "8000"))
        asyncio.run(serve(db, Controller(db, cloud), files, db_path().parent / "backups", port))
    elif args.command == "status":
        print(status(db))
    elif args.command == "password":
        ask_password(db)
    else:
        room = match_room(args.name)
        tracker.set_room(db, room)
        print(f"{room}: vale para o uso atual inteiro." if tracker.open_use(db) else f"{room}: vale para o próximo uso.")


if __name__ == "__main__":
    main()
