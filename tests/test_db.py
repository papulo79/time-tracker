"""Tests for the database module."""

import os
import tempfile
import unittest
from datetime import date

import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from db import Database, Entry


class TestDatabase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
        self.tmp.close()
        self.db = Database(self.tmp.name)

    def tearDown(self):
        os.unlink(self.tmp.name)

    def test_create_and_get_entry(self):
        eid = self.db.create_entry("2026-04-23", "09:00", "10:00", note="Test note", imputed=True)
        entry = self.db.get_entry(eid)
        self.assertIsNotNone(entry)
        assert entry is not None
        self.assertEqual(entry.date, "2026-04-23")
        self.assertEqual(entry.hour_start, "09:00")
        self.assertEqual(entry.hour_end, "10:00")
        self.assertEqual(entry.note, "Test note")
        self.assertTrue(entry.imputed)

    def test_get_entries_for_date_ordered(self):
        self.db.create_entry("2026-04-23", "10:00", "11:00")
        self.db.create_entry("2026-04-23", "08:00", "09:00")
        self.db.create_entry("2026-04-23", "09:00", "10:00")
        entries = self.db.get_entries_for_date("2026-04-23")
        self.assertEqual(len(entries), 3)
        self.assertEqual(entries[0].hour_start, "08:00")
        self.assertEqual(entries[1].hour_start, "09:00")
        self.assertEqual(entries[2].hour_start, "10:00")

    def test_update_note(self):
        eid = self.db.create_entry("2026-04-23", "09:00", "10:00")
        self.db.update_note(eid, "Updated note")
        entry = self.db.get_entry(eid)
        assert entry is not None
        self.assertEqual(entry.note, "Updated note")

    def test_update_imputed(self):
        eid = self.db.create_entry("2026-04-23", "09:00", "10:00")
        self.db.update_imputed(eid, True)
        entry = self.db.get_entry(eid)
        assert entry is not None
        self.assertTrue(entry.imputed)

    def test_delete_entry(self):
        eid = self.db.create_entry("2026-04-23", "09:00", "10:00")
        self.db.delete_entry(eid)
        self.assertIsNone(self.db.get_entry(eid))

    def test_get_or_create_entry_for_interval_creates(self):
        entry = self.db.get_or_create_entry_for_interval("2026-04-23", "09:00", "10:00")
        self.assertEqual(entry.hour_start, "09:00")
        self.assertIsNone(entry.note)

    def test_get_or_create_entry_for_interval_returns_existing(self):
        eid = self.db.create_entry("2026-04-23", "09:00", "10:00", note="Existing")
        entry = self.db.get_or_create_entry_for_interval("2026-04-23", "09:00", "10:00")
        self.assertEqual(entry.id, eid)
        self.assertEqual(entry.note, "Existing")

    def test_get_entry_for_interval(self):
        self.db.create_entry("2026-04-23", "09:00", "10:00")
        entry = self.db.get_entry_for_interval("2026-04-23", "09:00", "10:00")
        self.assertIsNotNone(entry)
        self.assertIsNone(self.db.get_entry_for_interval("2026-04-23", "11:00", "12:00"))


if __name__ == "__main__":
    unittest.main()
