"""Runs the real library against the mock gateway that ships with it."""

import unittest

from aiohttp.test_utils import TestServer
from connectlife import test_server as mock

from air.cloud import Cloud, Unavailable


def appliance(**changes) -> dict:
    status = {"t_power": "1", "t_work_mode": "2", "t_temp": "26", "f_temp_in": "28", "t_fan_speed": "0", "f_e_waterfull": "1", "f_e_push": "0"}
    return {
        "wifiId": "w", "deviceId": "d", "puid": "p", "deviceNickName": "Ar", "deviceFeatureCode": "200",
        "deviceFeatureName": "", "deviceTypeCode": "006", "deviceTypeName": "", "role": 1, "roomId": 1, "roomName": "",
        "offlineState": 1, "seq": 1, "bindTime": 0, "useTime": 0, "createTime": 0, "statusList": status, **changes,
    }


class CloudTest(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        for name, value in (
            ("failure_rate", 0), ("timeout_rate", 0), ("missing_rate", 0), ("no_status_rate", 0),
            ("partial_status_rate", 0), ("auth_error_rate", 0), ("reject_tokens", False),
        ):
            setattr(mock, name, value)
        self.server = TestServer(mock.create_app())
        await self.server.start_server()
        self.addAsyncCleanup(self.server.close)
        self.addCleanup(mock.appliances.clear)
        self.cloud = Cloud("a@example.com", "x", str(self.server.make_url("")).rstrip("/"))

    async def test_reads_the_state(self):
        mock.appliances["p"] = appliance()
        reading = await self.cloud.read()
        self.assertEqual((reading.is_on, reading.mode, reading.target_temp, reading.room_temp), (True, 2, 26, 28.0))
        self.assertEqual(reading.faults, ("f_e_waterfull",))

    async def test_offline_or_missing_unit_is_not_a_reading(self):
        mock.appliances["p"] = appliance(offlineState=0)
        with self.assertRaises(Unavailable):
            await self.cloud.read()
        mock.appliances.clear()
        with self.assertRaises(Unavailable):
            await self.cloud.read()
