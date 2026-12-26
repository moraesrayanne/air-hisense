import time
import unittest

from air import tracker
from air.cloud import CloudError, LoginRefused
from air.collector import Collector
from air.db import connect
from air.tracker import Reading


class FakeCloud:
    def __init__(self, *results):
        self.results = list(results)

    async def read(self):
        result = self.results.pop(0)
        if isinstance(result, Exception):
            raise result
        return result


class CollectorTest(unittest.IsolatedAsyncioTestCase):
    def collector(self, *results):
        db = connect(":memory:")
        self.addCleanup(db.close)
        return Collector(db, FakeCloud(*results))

    async def test_refused_login_doubles_the_wait_up_to_one_hour(self):
        now = int(time.time())
        c = self.collector(*[LoginRefused("x")] * 6, Reading(ts=now, is_on=False), LoginRefused("x"))
        with self.assertLogs("air"):
            waits = [await c.step() for _ in range(8)]
        self.assertEqual([w // 60 for w in waits], [5, 10, 20, 40, 60, 60, 1, 5])

    async def test_failures_close_the_use_after_ten_minutes(self):
        now = int(time.time())
        c = self.collector(CloudError("fora do ar"))
        tracker.record(c.db, Reading(ts=now - 660, is_on=True, mode=2))
        with self.assertLogs("air"):
            self.assertEqual(await c.step(), 60)
        self.assertIsNone(tracker.open_use(c.db))


if __name__ == "__main__":
    unittest.main()
