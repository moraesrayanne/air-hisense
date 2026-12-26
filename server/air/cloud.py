"""The only module that knows about ConnectLife, so it can be replaced later."""

import time

import aiohttp
from connectlife.api import ConnectLifeApi, LifeConnectAuthError, LifeConnectError

from .config import DEVICE_TYPE
from .tracker import Reading


class CloudError(Exception):
    """The reading failed; worth trying again on the next minute."""


class LoginRefused(CloudError):
    """The account was refused; wait before trying again."""


class Unavailable(CloudError):
    """The cloud answered, but the air conditioner is offline or missing."""


def _integer(value: object) -> int | None:
    return int(value) if isinstance(value, (int, float)) else None


class Cloud:
    def __init__(self, email: str, password: str, server: str | None = None):
        self._api = ConnectLifeApi(email, password, server)
        self._puid: str | None = None

    async def send(self, properties: dict[str, int]) -> None:
        if self._puid is None:
            raise Unavailable("o ar ainda não foi encontrado")
        try:
            # t_beep = 0 in the same command keeps the unit from beeping
            values = {key: str(value) for key, value in {**properties, "t_beep": 0}.items()}
            await self._api.update_appliance(self._puid, values)
        except LifeConnectAuthError as error:
            raise LoginRefused(str(error)) from error
        except (LifeConnectError, aiohttp.ClientError, TimeoutError) as error:
            raise CloudError(str(error) or type(error).__name__) from error

    async def read(self) -> Reading:
        try:
            appliances = await self._api.get_appliances()
        except LifeConnectAuthError as error:
            raise LoginRefused(str(error)) from error
        except (LifeConnectError, aiohttp.ClientError, TimeoutError) as error:
            raise CloudError(str(error) or type(error).__name__) from error

        units = [a for a in appliances if a.device_type_code == DEVICE_TYPE]
        if len(units) != 1:
            raise Unavailable(f"esperava 1 ar portátil na conta, encontrei {len(units)}")
        unit, status = units[0], units[0].status_list
        self._puid = unit.puid
        if unit.offline_state != 1:
            raise Unavailable("o ar está sem conexão")
        if unit.status_list_cached or "t_power" not in status:
            raise Unavailable("a nuvem não mandou o estado do ar")
        room_temp = status.get("f_temp_in")
        return Reading(
            ts=int(time.time()),
            is_on=status["t_power"] == 1,
            mode=_integer(status.get("t_work_mode")),
            fan=_integer(status.get("t_fan_speed")),
            target_temp=_integer(status.get("t_temp")),
            room_temp=float(room_temp) if isinstance(room_temp, (int, float)) else None,
            faults=tuple(sorted(k for k, v in status.items() if k.startswith("f_e_") and v not in (0, ""))),
            swing=status.get("t_up_down") == 1,
            sleep=status.get("t_sleep") == 1,
            quick=status.get("t_super") == 1,
        )
