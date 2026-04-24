"""Tests for YouTrack client module."""

import os
import sys
import unittest
from datetime import datetime
from unittest.mock import patch, MagicMock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from youtrack_client import YouTrackClient, YouTrackError, YouTrackAuthError, parse_duration, format_duration


class TestParseDuration(unittest.TestCase):
    def test_hours_and_minutes(self):
        self.assertEqual(parse_duration("2h 45m"), 165)
        self.assertEqual(parse_duration("2h45m"), 165)
        self.assertEqual(parse_duration("2H 45M"), 165)

    def test_only_hours(self):
        self.assertEqual(parse_duration("3h"), 180)
        self.assertEqual(parse_duration("1H"), 60)

    def test_only_minutes(self):
        self.assertEqual(parse_duration("30m"), 30)
        self.assertEqual(parse_duration("90M"), 90)

    def test_plain_number(self):
        self.assertEqual(parse_duration("45"), 45)

    def test_invalid_format(self):
        with self.assertRaises(ValueError):
            parse_duration("abc")
        with self.assertRaises(ValueError):
            parse_duration("")


class TestFormatDuration(unittest.TestCase):
    def test_hours_and_minutes(self):
        self.assertEqual(format_duration(165), "2h 45m")

    def test_only_hours(self):
        self.assertEqual(format_duration(120), "2h")

    def test_only_minutes(self):
        self.assertEqual(format_duration(30), "30m")


class TestYouTrackClient(unittest.TestCase):
    def setUp(self):
        self.client = YouTrackClient("https://test.youtrack.cloud", "perm:test-token")

    @patch("urllib.request.urlopen")
    def test_get_my_open_issues(self, mock_urlopen):
        mock_response = MagicMock()
        mock_response.read.return_value = b'[{"id":"1","idReadable":"TEST-1","summary":"Fix bug","project":{"name":"TEST"}}]'
        mock_urlopen.return_value.__enter__.return_value = mock_response

        issues = self.client.get_my_open_issues()
        self.assertEqual(len(issues), 1)
        self.assertEqual(issues[0].id_readable, "TEST-1")
        self.assertEqual(issues[0].summary, "Fix bug")
        self.assertEqual(issues[0].project_name, "TEST")

    @patch("urllib.request.urlopen")
    def test_add_work_item(self, mock_urlopen):
        mock_response = MagicMock()
        mock_response.read.return_value = b'{"id":"wi-1","duration":{"minutes":90,"presentation":"1h 30m"}}'
        mock_urlopen.return_value.__enter__.return_value = mock_response

        result = self.client.add_work_item("issue-1", 90, "Worked on feature")
        self.assertEqual(result["id"], "wi-1")

    @patch("urllib.request.urlopen")
    def test_auth_error(self, mock_urlopen):
        from urllib.error import HTTPError
        mock_urlopen.side_effect = HTTPError(
            "https://test.youtrack.cloud/api/issues",
            401, "Unauthorized", {}, None
        )
        with self.assertRaises(YouTrackAuthError):
            self.client.get_my_open_issues()

    @patch("urllib.request.urlopen")
    def test_connection_error(self, mock_urlopen):
        from urllib.error import URLError
        mock_urlopen.side_effect = URLError("No connection")
        with self.assertRaises(Exception):
            self.client.get_my_open_issues()


if __name__ == "__main__":
    unittest.main()
