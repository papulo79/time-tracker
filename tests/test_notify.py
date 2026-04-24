"""Tests for the notification module logic."""

import os
import sys
import unittest
from datetime import datetime

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from timetracker_notify import get_previous_interval, should_notify, is_workday_end, is_notification_time
from config import Config


class TestGetPreviousInterval(unittest.TestCase):
    def test_hourly_interval(self):
        now = datetime(2026, 4, 23, 14, 0)
        start, end = get_previous_interval(now, 60)
        self.assertEqual(start, "13:00")
        self.assertEqual(end, "14:00")

    def test_half_hour_interval(self):
        now = datetime(2026, 4, 23, 14, 30)
        start, end = get_previous_interval(now, 30)
        self.assertEqual(start, "14:00")
        self.assertEqual(end, "14:30")

    def test_quarter_hour_interval(self):
        now = datetime(2026, 4, 23, 14, 15)
        start, end = get_previous_interval(now, 15)
        self.assertEqual(start, "14:00")
        self.assertEqual(end, "14:15")

    def test_cross_midnight_not_needed_for_normal_use(self):
        now = datetime(2026, 4, 23, 0, 0)
        start, end = get_previous_interval(now, 60)
        self.assertEqual(start, "23:00")
        self.assertEqual(end, "00:00")


class TestShouldNotify(unittest.TestCase):
    def test_within_work_hours_and_days(self):
        config = Config(workday_start="08:00", workday_end="18:00", work_days=["thursday"])
        now = datetime(2026, 4, 23, 14, 0)  # Thursday in 2026
        self.assertTrue(should_notify(now, config))

    def test_outside_work_hours(self):
        config = Config(workday_start="08:00", workday_end="18:00")
        now = datetime(2026, 4, 23, 7, 0)
        self.assertFalse(should_notify(now, config))
        now = datetime(2026, 4, 23, 18, 1)
        self.assertFalse(should_notify(now, config))

    def test_workday_end_notification(self):
        """At exactly workday_end, we should notify (end of day special case)."""
        config = Config(workday_start="08:00", workday_end="18:00")
        now = datetime(2026, 4, 23, 18, 0)
        self.assertTrue(should_notify(now, config))

    def test_skip_weekends(self):
        config = Config(skip_weekends=True, work_days=["monday", "tuesday", "wednesday", "thursday", "friday"])
        saturday = datetime(2026, 4, 25, 10, 0)
        self.assertFalse(should_notify(saturday, config))
        sunday = datetime(2026, 4, 26, 10, 0)
        self.assertFalse(should_notify(sunday, config))

    def test_custom_work_days(self):
        config = Config(work_days=["monday", "wednesday", "friday"])
        monday = datetime(2026, 4, 27, 10, 0)
        tuesday = datetime(2026, 4, 28, 10, 0)
        self.assertTrue(should_notify(monday, config))
        self.assertFalse(should_notify(tuesday, config))


class TestIsWorkdayEnd(unittest.TestCase):
    def test_exact_end_time(self):
        config = Config(workday_end="16:20")
        now = datetime(2026, 4, 23, 16, 20)
        self.assertTrue(is_workday_end(now, config))

    def test_not_end_time(self):
        config = Config(workday_end="16:20")
        now = datetime(2026, 4, 23, 16, 19)
        self.assertFalse(is_workday_end(now, config))
        now = datetime(2026, 4, 23, 16, 21)
        self.assertFalse(is_workday_end(now, config))


class TestIsNotificationTime(unittest.TestCase):
    def test_hourly_interval(self):
        config = Config(interval_minutes=60)
        # Should notify at :00
        self.assertTrue(is_notification_time(datetime(2026, 4, 23, 14, 0), config.interval_minutes))
        # Should NOT notify at other minutes
        self.assertFalse(is_notification_time(datetime(2026, 4, 23, 14, 1), config.interval_minutes))
        self.assertFalse(is_notification_time(datetime(2026, 4, 23, 14, 30), config.interval_minutes))

    def test_half_hour_interval(self):
        config = Config(interval_minutes=30)
        self.assertTrue(is_notification_time(datetime(2026, 4, 23, 14, 0), config.interval_minutes))
        self.assertTrue(is_notification_time(datetime(2026, 4, 23, 14, 30), config.interval_minutes))
        self.assertFalse(is_notification_time(datetime(2026, 4, 23, 14, 15), config.interval_minutes))

    def test_quarter_hour_interval(self):
        config = Config(interval_minutes=15)
        self.assertTrue(is_notification_time(datetime(2026, 4, 23, 14, 0), config.interval_minutes))
        self.assertTrue(is_notification_time(datetime(2026, 4, 23, 14, 15), config.interval_minutes))
        self.assertTrue(is_notification_time(datetime(2026, 4, 23, 14, 30), config.interval_minutes))
        self.assertTrue(is_notification_time(datetime(2026, 4, 23, 14, 45), config.interval_minutes))
        self.assertFalse(is_notification_time(datetime(2026, 4, 23, 14, 10), config.interval_minutes))


if __name__ == "__main__":
    unittest.main()
