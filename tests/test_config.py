"""Tests for the configuration module."""

import json
import os
import tempfile
import unittest

import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from config import Config, load_config, save_config


class TestConfig(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.NamedTemporaryFile(mode="w", suffix=".json", delete=False)
        self.tmp.close()

    def tearDown(self):
        os.unlink(self.tmp.name)

    def test_default_config(self):
        c = Config()
        self.assertEqual(c.interval_minutes, 60)
        self.assertEqual(c.workday_start, "08:00")
        self.assertEqual(c.workday_end, "18:00")
        self.assertTrue(c.sound_enabled)
        self.assertTrue(c.skip_weekends)
        self.assertEqual(c.work_days, ["monday", "tuesday", "wednesday", "thursday", "friday"])

    def test_config_from_dict(self):
        data = {
            "interval_minutes": 30,
            "workday_start": "09:00",
            "workday_end": "17:00",
            "sound_enabled": False,
            "skip_weekends": False,
            "work_days": ["monday", "wednesday", "friday"],
        }
        c = Config.from_dict(data)
        self.assertEqual(c.interval_minutes, 30)
        self.assertEqual(c.workday_start, "09:00")
        self.assertEqual(c.workday_end, "17:00")
        self.assertFalse(c.sound_enabled)
        self.assertFalse(c.skip_weekends)
        self.assertEqual(c.work_days, ["monday", "wednesday", "friday"])

    def test_save_and_load(self):
        c = Config(interval_minutes=45, workday_start="07:00", workday_end="15:00")
        save_config(c, self.tmp.name)
        loaded = load_config(self.tmp.name)
        self.assertEqual(loaded.interval_minutes, 45)
        self.assertEqual(loaded.workday_start, "07:00")
        self.assertEqual(loaded.workday_end, "15:00")

    def test_load_creates_default_if_missing(self):
        tmpdir = tempfile.mkdtemp()
        missing_path = os.path.join(tmpdir, "config.json")
        loaded = load_config(missing_path)
        self.assertEqual(loaded.interval_minutes, 60)
        self.assertTrue(os.path.exists(missing_path))
        os.unlink(missing_path)
        os.rmdir(tmpdir)

    def test_to_dict_roundtrip(self):
        c = Config(work_days=["monday", "tuesday"])
        d = c.to_dict()
        self.assertIn("work_days", d)
        c2 = Config.from_dict(d)
        self.assertEqual(c2.work_days, ["monday", "tuesday"])


if __name__ == "__main__":
    unittest.main()
