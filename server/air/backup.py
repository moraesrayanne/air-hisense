"""A copy of the history every day, keeping the last two weeks."""

import asyncio
import logging
import sqlite3
from datetime import datetime
from pathlib import Path

from .config import BACKUPS_KEPT, TZ

log = logging.getLogger("air")


def backup(db: sqlite3.Connection, folder: Path) -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / f"air-{datetime.now(TZ).date().isoformat()}.db"
    if not target.exists():
        partial = target.with_suffix(".tmp")
        partial.unlink(missing_ok=True)
        db.execute("VACUUM INTO ?", (str(partial),))
        partial.rename(target)
        for old in sorted(folder.glob("air-*.db"))[:-BACKUPS_KEPT]:
            old.unlink()
    return target


async def backup_daily(db: sqlite3.Connection, folder: Path) -> None:
    while True:
        try:
            backup(db, folder)
        except (OSError, sqlite3.Error):
            log.exception("backup falhou")
        await asyncio.sleep(3600)
