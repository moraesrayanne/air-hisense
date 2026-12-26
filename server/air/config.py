"""Fixed rules from the product spec, plus the settings read from the environment."""

import os
import re
from pathlib import Path
from zoneinfo import ZoneInfo

TZ = ZoneInfo("America/Sao_Paulo")

POLL_SECONDS = 60
MAX_CREDIT_SECONDS = 3 * 60  # how much time a single reading can account for
GAP_SECONDS = 10 * 60  # after this long without a reading, the use is closed
AUTH_WAIT_SECONDS = 5 * 60  # doubled on every refused login
AUTH_WAIT_MAX_SECONDS = 60 * 60

# From the label on the unit. The estimate assumes the compressor never stops.
COOLING_WATTS = 1100
FAN_WATTS = 127
MODE_FAN = 0


# Room names are personal, so they come from the environment. The first one is the starting room.
def parse_rooms(text: str) -> tuple[str, ...]:
    return tuple(name.strip() for name in re.split("[;,]", text) if name.strip()) or ("Quarto",)


ROOMS = parse_rooms(os.environ.get("AIR_ROOMS", ""))
DEFAULT_PRICE = 1.28  # R$ per kWh
DEFAULT_LIMIT = 250  # R$ per month

CONFIRM_AFTER_SECONDS = (12, 25, 46)  # extra readings after a command
TIMER_RETRY_SECONDS = 60
TIMER_MAX_ATTEMPTS = 60

SESSION_SECONDS = 180 * 24 * 3600
BACKUPS_KEPT = 14

DEVICE_TYPE = "006"  # portable air conditioner


def db_path() -> Path:
    return Path(os.environ.get("AIR_DB", "data/air.db"))


def credentials() -> tuple[str, str]:
    email = os.environ.get("CONNECTLIFE_EMAIL", "").strip()
    password = os.environ.get("CONNECTLIFE_PASSWORD", "")
    if not email or not password:
        raise SystemExit("Faltam CONNECTLIFE_EMAIL e CONNECTLIFE_PASSWORD. Rode ./configurar.sh")
    return email, password
