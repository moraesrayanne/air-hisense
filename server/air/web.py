"""The HTTP side: login, state, commands, history and the app's files."""

import asyncio
import logging
import math
import sqlite3
from datetime import date, datetime, timedelta
from pathlib import Path
from urllib.parse import urlsplit

from aiohttp import web

from . import auth, history, tracker
from .backup import backup_daily
from .config import COOLING_WATTS, DEFAULT_LIMIT, ROOMS, SESSION_SECONDS, TZ
from .controller import FANS, MODES, CommandError, Controller
from .db import get_setting, set_setting

log = logging.getLogger("air")

COOKIE = "__Host-air"
OPEN_ROUTES = {"/api/login", "/api/health"}
HEADERS = {
    "Content-Security-Policy": "default-src 'none'; script-src 'self'; style-src 'self'; font-src 'self';"
    " img-src 'self' data:; connect-src 'self'; manifest-src 'self'; worker-src 'self'; base-uri 'none';"
    " form-action 'self'; frame-ancestors 'none'",
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "same-origin",
}
CONTROLLER = web.AppKey("controller", Controller)
DB = web.AppKey("db", sqlite3.Connection)
ATTEMPTS = web.AppKey("attempts", auth.Attempts)
MODE_NAMES = {value: key for key, value in MODES.items()}
FAN_NAMES = {value: key for key, value in FANS.items()}


def error(status: int, message: str) -> web.Response:
    return web.json_response({"error": message}, status=status)


def client_address(request: web.Request) -> str:
    # Caddy writes the real address last; anything before it came from the client.
    return request.headers.get("X-Forwarded-For", request.remote or "").split(",")[-1].strip()


@web.middleware
async def guard(request: web.Request, handler) -> web.StreamResponse:
    if request.path.startswith("/api/"):
        origin = request.headers.get("Origin")
        if request.method not in ("GET", "HEAD") and origin and urlsplit(origin).netloc != request.host:
            return error(403, "Origem recusada.")
        if request.path not in OPEN_ROUTES and not auth.valid_session(request.app[DB], request.cookies.get(COOKIE, "")):
            return error(401, "Entre de novo.")
    try:
        response = await handler(request)
    except web.HTTPException as problem:
        if not request.path.startswith("/api/"):
            raise
        response = error(problem.status, "Não encontrado." if problem.status == 404 else "Pedido inválido.")
    if request.path.startswith("/api/"):
        response.headers["Cache-Control"] = "no-store"
    return response


async def add_headers(_request: web.Request, response: web.StreamResponse) -> None:
    for name, value in HEADERS.items():
        response.headers.setdefault(name, value)


async def body(request: web.Request) -> dict:
    try:
        data = await request.json()
    except ValueError:
        data = None
    if request.content_type != "application/json" or not isinstance(data, dict):
        raise web.HTTPBadRequest
    return data


# -- login --------------------------------------------------------------------


async def login(request: web.Request) -> web.Response:
    db, attempts, address = request.app[DB], request.app[ATTEMPTS], client_address(request)
    password = (await body(request)).get("password")
    if attempts.blocked(address):
        return error(429, "Muitas tentativas. Espere 15 minutos.")
    if get_setting(db, "password") is None:
        return error(503, "A senha do app ainda não foi criada.")
    if not isinstance(password, str) or len(password) > 200 or not auth.check_password(db, password):
        attempts.failed(address)
        return error(401, "Senha incorreta.")
    attempts.clear(address)
    response = web.json_response({"ok": True})
    response.set_cookie(
        COOKIE, auth.new_session(db), max_age=SESSION_SECONDS, path="/", secure=True, httponly=True, samesite="Lax"
    )
    return response


async def logout(request: web.Request) -> web.Response:
    auth.end_session(request.app[DB], request.cookies.get(COOKIE, ""))
    response = web.json_response({"ok": True})
    response.del_cookie(COOKIE, path="/", secure=True, httponly=True, samesite="Lax")
    return response


async def health(_request: web.Request) -> web.Response:
    return web.json_response({"ok": True})


# -- state and control ----------------------------------------------------------


def price_now(db: sqlite3.Connection, today: date) -> sqlite3.Row:
    return db.execute(
        "SELECT * FROM prices WHERE valid_from <= ? ORDER BY valid_from DESC LIMIT 1", (today.isoformat(),)
    ).fetchone()


def state_of(app: web.Application) -> dict:
    controller, db = app[CONTROLLER], app[DB]
    now = datetime.now(TZ)
    values, reading = controller.values(), controller.reading
    use = tracker.open_use(db)
    last = db.execute("SELECT * FROM uses WHERE ended_at IS NOT NULL ORDER BY started_at DESC LIMIT 1").fetchone()
    timer, price = controller.timer, price_now(db, now.date())
    next_price = db.execute("SELECT * FROM prices WHERE valid_from > ? ORDER BY valid_from LIMIT 1", (now.date().isoformat(),)).fetchone()
    forecast = history.forecast(db, now)
    stored = tracker.last_reading(db)
    return {
        "now": int(now.timestamp()),
        "online": controller.online,
        "lastReadAt": reading.ts if reading else stored["ts"] if stored else None,
        "on": None if values["on"] is None else bool(values["on"]),
        "mode": MODE_NAMES.get(values["mode"]),
        "temp": values["temp"],
        "fan": FAN_NAMES.get(values["fan"]),
        "swing": bool(values["swing"]), "sleep": bool(values["sleep"]), "quick": bool(values["quick"]),
        "pending": controller.pending is not None,
        "roomTemp": reading.room_temp if reading else None,
        "faults": list(reading.faults) if reading else [],
        "room": tracker.current_room(db), "rooms": list(ROOMS),
        "use": history.use_row(db, use) if use else None,
        "lastUse": history.use_row(db, last) if last else None,
        "timer": {"offAt": timer["off_at"], "minutes": timer["minutes"]} if timer else None,
        "notice": {"text": controller.notice.text, "retry": controller.notice.retry} if controller.notice else None,
        "settings": {
            "price": price["per_kwh"], "priceFrom": price["valid_from"],
            "nextPrice": {"price": next_price["per_kwh"], "from": next_price["valid_from"]} if next_price else None,
            "limit": float(get_setting(db, "limit") or DEFAULT_LIMIT),
            "watts": COOLING_WATTS, "forecast": forecast,
        },
    }


async def get_state(request: web.Request) -> web.Response:
    return web.json_response(state_of(request.app))


async def post_command(request: web.Request) -> web.Response:
    try:
        await request.app[CONTROLLER].command(await body(request))
    except ValueError:
        return error(400, "Comando inválido.")
    except CommandError as problem:
        return error(502, str(problem))
    return web.json_response(state_of(request.app))


async def post_refresh(request: web.Request) -> web.Response:
    request.app[CONTROLLER].refresh()
    return web.json_response(state_of(request.app))


async def delete_notice(request: web.Request) -> web.Response:
    request.app[CONTROLLER].notice = None
    return web.json_response(state_of(request.app))


async def post_timer(request: web.Request) -> web.Response:
    data, now = await body(request), datetime.now(TZ)
    minutes, clock = data.get("minutes"), data.get("time")
    if type(minutes) is int and 1 <= minutes <= 24 * 60:
        off_at = int(now.timestamp()) + minutes * 60
    else:
        try:
            at = datetime.strptime(clock, "%H:%M").time()
        except (TypeError, ValueError):
            return error(400, "Horário inválido.")
        off = datetime.combine(now.date(), at, TZ)
        off_at, minutes = int((off if off > now else off + timedelta(days=1)).timestamp()), None
    try:
        request.app[CONTROLLER].set_timer(off_at, minutes)
    except CommandError as problem:
        return error(409, str(problem))
    return web.json_response(state_of(request.app))


async def delete_timer(request: web.Request) -> web.Response:
    request.app[CONTROLLER].clear_timer()
    return web.json_response(state_of(request.app))


async def post_room(request: web.Request) -> web.Response:
    try:
        tracker.set_room(request.app[DB], (await body(request)).get("room"))
    except ValueError as problem:
        return error(400, str(problem))
    return web.json_response(state_of(request.app))


async def post_settings(request: web.Request) -> web.Response:
    data, db = await body(request), request.app[DB]
    price, limit = data.get("price"), data.get("limit")
    for value, low, high in ((price, 0.01, 20), (limit, 1, 100_000)):
        if value is not None and (
            type(value) not in (int, float) or not math.isfinite(value) or not low <= value <= high
        ):
            return error(400, "Valor inválido.")
    if price is not None:
        try:
            since = date.fromisoformat(data.get("priceFrom"))
            if since.year < 2001:
                raise ValueError
        except (TypeError, ValueError):
            return error(400, "Data inválida.")
        with db:  # from this date on there is only this price
            db.execute("DELETE FROM prices WHERE valid_from >= ?", (since.isoformat(),))
            db.execute("INSERT INTO prices VALUES (?, ?)", (since.isoformat(), price))
    if limit is not None:
        set_setting(db, "limit", str(limit))
    return web.json_response(state_of(request.app))


async def get_history(request: web.Request) -> web.Response:
    now = datetime.now(TZ)
    try:
        day = date.fromisoformat(request.query.get("date") or now.date().isoformat())
        if day.year < 2000:
            raise ValueError
        return web.json_response(history.history(request.app[DB], request.query.get("period", "month"), day, now))
    except ValueError:
        return error(400, "Período inválido.")


# -- app files ------------------------------------------------------------------


def add_files(app: web.Application, folder: Path) -> None:
    async def index(_request: web.Request) -> web.FileResponse:
        return web.FileResponse(folder / "index.html", headers={"Cache-Control": "no-cache"})

    def static_file(path: Path):
        async def send(_request: web.Request) -> web.FileResponse:
            return web.FileResponse(path, headers={"Cache-Control": "no-cache"})
        return send

    app.router.add_get("/", index)
    for path in folder.iterdir():
        if path.is_file() and path.name != "index.html":
            app.router.add_get(f"/{path.name}", static_file(path))

    async def asset(request: web.Request) -> web.FileResponse:
        path = folder / "assets" / request.match_info["name"]
        if not path.is_file():
            raise web.HTTPNotFound
        return web.FileResponse(path, headers={"Cache-Control": "public, max-age=31536000, immutable"})

    app.router.add_get("/assets/{name:[A-Za-z0-9_.-]+}", asset)


def make_app(db: sqlite3.Connection, controller: Controller, files: Path | None = None) -> web.Application:
    app = web.Application(middlewares=[guard], client_max_size=16 * 1024)
    app[DB], app[CONTROLLER], app[ATTEMPTS] = db, controller, auth.Attempts()
    app.on_response_prepare.append(add_headers)
    app.add_routes([
        web.post("/api/login", login), web.post("/api/logout", logout), web.get("/api/health", health),
        web.get("/api/state", get_state), web.post("/api/command", post_command), web.post("/api/refresh", post_refresh),
        web.delete("/api/notice", delete_notice), web.post("/api/timer", post_timer), web.delete("/api/timer", delete_timer), web.post("/api/room", post_room),
        web.post("/api/settings", post_settings), web.get("/api/history", get_history),
    ])
    if files is not None and (files / "index.html").is_file():
        add_files(app, files)
    return app


async def serve(db: sqlite3.Connection, controller: Controller, files: Path, backups: Path, port: int) -> None:
    runner = web.AppRunner(make_app(db, controller, files), access_log=None)
    await runner.setup()
    await web.TCPSite(runner, port=port).start()
    log.info("app na porta %s", port)
    try:
        await asyncio.gather(controller.run(), backup_daily(db, backups))
    finally:
        await runner.cleanup()
