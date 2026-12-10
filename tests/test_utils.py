import unittest
from datetime import datetime as dt
import pytz
import logging
import singer.utils as u


class TestFormat(unittest.TestCase):
    def test_small_years(self):
        self.assertEqual(u.strftime(dt(90, 1, 1, tzinfo=pytz.UTC)),
                         "0090-01-01T00:00:00.000000Z")

    def test_round_trip(self):
        now = dt.utcnow().replace(tzinfo=pytz.UTC)
        dtime = u.strftime(now)
        pdtime = u.strptime_to_utc(dtime)
        fdtime = u.strftime(pdtime)
        self.assertEqual(dtime, fdtime)


class TestStrptimeLimits(unittest.TestCase):
    def test_rejects_long_string(self):
        for fn in (u.strptime_to_utc, u.strptime_with_tz):
            with self.assertRaises(ValueError):
                fn("1." * 1000000)

    def test_rejects_non_string(self):
        for fn in (u.strptime_to_utc, u.strptime_with_tz):
            with self.assertRaises(ValueError):
                fn(12345)

    def test_bytes(self):
        for fn in (u.strptime_to_utc, u.strptime_with_tz):
            self.assertEqual(fn(b"2017-01-01T00:00:00Z").year, 2017)
            with self.assertRaises(ValueError):
                fn(b"1." * 1000000)

    def test_accepts_realistic_strings(self):
        for s in ("2017-01-01T00:00:00Z", "2017-01-01T00:00:00.123456+05:30",
                  "Mon, 02 Jan 2017 15:04:05 GMT"):
            self.assertEqual(u.strptime_to_utc(s).tzinfo, pytz.UTC)


class TestHandleException(unittest.TestCase):
    def setUp(self):
        self.logger = logging.getLogger(__name__)

    def test_successful_fn(self):
        @u.handle_top_exception(self.logger)
        def foo():
            return 3
        self.assertEqual(foo(), 3)

    def test_exception_fn(self):
        @u.handle_top_exception(self.logger)
        def foo():
            raise RuntimeError("foo")
        self.assertRaises(RuntimeError, foo)
