from datetime import datetime

from air.cloud import CloudError
from air.config import TZ
from air.tracker import Reading

NAMES = {"t_power": "is_on", "t_work_mode": "mode", "t_temp": "target_temp", "t_fan_speed": "fan",
         "t_up_down": "swing", "t_sleep": "sleep", "t_super": "quick"}


def at(text: str) -> int:
    return int(datetime.fromisoformat(text).replace(tzinfo=TZ).timestamp())


class FakeUnit:
    """An air conditioner with its own clock. `obeys` and `reachable` simulate trouble."""

    def __init__(self, now: float):
        self.now = now
        self.status = {"is_on": True, "mode": 2, "target_temp": 26, "fan": 0, "swing": False, "sleep": False, "quick": False}
        self.sent, self.obeys, self.reachable, self.error = [], True, True, None

    def clock(self) -> float:
        return self.now

    async def read(self) -> Reading:
        if self.error:
            raise self.error
        if not self.reachable:
            raise CloudError("sem conexão")
        return Reading(ts=int(self.now), room_temp=28.0, **self.status)

    async def send(self, properties):
        if self.error:
            raise self.error
        if not self.reachable:
            raise CloudError("sem conexão")
        self.sent.append(properties)
        if self.obeys:
            for key, value in properties.items():
                name = NAMES[key]
                self.status[name] = bool(value) if name in ("is_on", "swing", "sleep", "quick") else value
            if properties.get("t_super") == 1:
                self.status.update(target_temp=16, fan=4)
