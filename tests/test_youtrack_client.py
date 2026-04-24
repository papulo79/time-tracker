"""Tests for YouTrack client module."""

import os
import sys
import unittest
from datetime import datetime
from unittest.mock import patch, MagicMock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from youtrack_client import (
    YouTrackClient,
    YouTrackError,
    YouTrackAuthError,
    YouTrackConnectionError,
    YouTrackIssue,
    parse_duration,
    format_duration,
)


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


class TestYouTrackIssue(unittest.TestCase):
    def test_is_resolved_by_timestamp(self):
        issue = YouTrackIssue(id="1", id_readable="TEST-1", summary="X", resolved=12345)
        self.assertTrue(issue.is_resolved)

    def test_is_resolved_by_state(self):
        issue = YouTrackIssue(
            id="1", id_readable="TEST-1", summary="X",
            resolved=None, state_is_resolved=True
        )
        self.assertTrue(issue.is_resolved)

    def test_is_not_resolved(self):
        issue = YouTrackIssue(
            id="1", id_readable="TEST-1", summary="X",
            resolved=None, state_is_resolved=False
        )
        self.assertFalse(issue.is_resolved)

    def test_display_label(self):
        issue = YouTrackIssue(id="1", id_readable="TEST-1", summary="Fix bug")
        self.assertEqual(issue.display_label, "TEST-1  Fix bug")

    def test_display_details(self):
        issue = YouTrackIssue(
            id="1", id_readable="TEST-1", summary="Fix bug",
            state_name="Hecho", assignee_name="John", project_short_name="TEST"
        )
        self.assertIn("Estado: Hecho", issue.display_details)
        self.assertIn("Asignado: John", issue.display_details)
        self.assertIn("Proyecto: TEST", issue.display_details)


class TestYouTrackClient(unittest.TestCase):
    def setUp(self):
        self.client = YouTrackClient("https://test.youtrack.cloud", "perm:test-token")

    @patch("urllib.request.urlopen")
    def test_get_current_user(self, mock_urlopen):
        mock_response = MagicMock()
        mock_response.read.return_value = b'{"id":"1","login":"john","name":"John Doe","email":"john@test.com"}'
        mock_urlopen.return_value.__enter__.return_value = mock_response

        user = self.client.get_current_user()
        self.assertEqual(user["login"], "john")
        self.assertEqual(user["name"], "John Doe")

    @patch("urllib.request.urlopen")
    def test_get_my_open_tasks(self, mock_urlopen):
        mock_response = MagicMock()
        mock_response.read.return_value = (
            b'[{"id":"1","idReadable":"TEST-1","summary":"Fix bug",'
            b'"project":{"name":"TEST","shortName":"TS"},'
            b'"customFields":[{"name":"State","value":{"name":"Desarrollar","isResolved":false}}]}]'
        )
        mock_urlopen.return_value.__enter__.return_value = mock_response

        issues = self.client.get_my_open_tasks()
        self.assertEqual(len(issues), 1)
        self.assertEqual(issues[0].id_readable, "TEST-1")
        self.assertEqual(issues[0].summary, "Fix bug")
        self.assertEqual(issues[0].project_name, "TEST")
        self.assertEqual(issues[0].state_name, "Desarrollar")
        self.assertFalse(issues[0].is_resolved)

    @patch("urllib.request.urlopen")
    def test_search_my_open_tasks(self, mock_urlopen):
        mock_response = MagicMock()
        mock_response.read.return_value = (
            b'[{"id":"2","idReadable":"TEST-2","summary":"API work",'
            b'"project":{"name":"API","shortName":"API"},'
            b'"customFields":[{"name":"Assignee","value":{"login":"me","fullName":"Me"}}]}]'
        )
        mock_urlopen.return_value.__enter__.return_value = mock_response

        issues = self.client.search_my_open_tasks("API")
        self.assertEqual(len(issues), 1)
        self.assertEqual(issues[0].id_readable, "TEST-2")

    @patch("urllib.request.urlopen")
    def test_search_global_open_tasks(self, mock_urlopen):
        mock_response = MagicMock()
        mock_response.read.return_value = (
            b'[{"id":"3","idReadable":"GEN-1","summary":"General task",'
            b'"project":{"name":"General","shortName":"GEN"}}]'
        )
        mock_urlopen.return_value.__enter__.return_value = mock_response

        issues = self.client.search_global_open_tasks("general")
        self.assertEqual(len(issues), 1)
        self.assertEqual(issues[0].id_readable, "GEN-1")

    @patch("urllib.request.urlopen")
    def test_search_advanced(self, mock_urlopen):
        mock_response = MagicMock()
        mock_response.read.return_value = (
            b'[{"id":"4","idReadable":"ADV-1","summary":"Advanced",'
            b'"project":{"name":"ADV","shortName":"ADV"}}]'
        )
        mock_urlopen.return_value.__enter__.return_value = mock_response

        issues = self.client.search_advanced("project: ADV sort by: updated desc")
        self.assertEqual(len(issues), 1)
        self.assertEqual(issues[0].id_readable, "ADV-1")

    @patch("urllib.request.urlopen")
    def test_pagination(self, mock_urlopen):
        """Test that pagination fetches all pages."""
        call_count = 0
        responses = [
            # First page: 2 items (full page)
            b'[{"id":"1","idReadable":"A-1","summary":"A1","project":{"name":"P"}},'
            b'{"id":"2","idReadable":"A-2","summary":"A2","project":{"name":"P"}}]',
            # Second page: 1 item (partial, last page)
            b'[{"id":"3","idReadable":"A-3","summary":"A3","project":{"name":"P"}}]',
        ]
        
        def side_effect(*args, **kwargs):
            nonlocal call_count
            idx = call_count
            call_count += 1
            mock_resp = MagicMock()
            if idx < len(responses):
                mock_resp.read.return_value = responses[idx]
            else:
                mock_resp.read.return_value = b'[]'
            # Make it work as context manager
            mock_resp.__enter__ = MagicMock(return_value=mock_resp)
            mock_resp.__exit__ = MagicMock(return_value=False)
            return mock_resp

        mock_urlopen.side_effect = side_effect
        # Override top to 2 for testing pagination
        issues = self.client._search_issues_paginated("#Unresolved", top=2)
        self.assertEqual(len(issues), 3)
        self.assertEqual(issues[0].id_readable, "A-1")
        self.assertEqual(issues[1].id_readable, "A-2")
        self.assertEqual(issues[2].id_readable, "A-3")

    @patch("urllib.request.urlopen")
    def test_defensive_resolved_filter(self, mock_urlopen):
        """Test that resolved issues are filtered out by default."""
        mock_response = MagicMock()
        mock_response.read.return_value = (
            b'[{"id":"1","idReadable":"R-1","summary":"Resolved","resolved":12345,"project":{"name":"P"}},'
            b'{"id":"2","idReadable":"O-1","summary":"Open","resolved":null,"project":{"name":"P"}}]'
        )
        mock_urlopen.return_value.__enter__.return_value = mock_response

        issues = self.client.get_my_open_tasks()
        # Only the open issue should remain
        self.assertEqual(len(issues), 1)
        self.assertEqual(issues[0].id_readable, "O-1")

    @patch("urllib.request.urlopen")
    def test_include_resolved(self, mock_urlopen):
        """Test that resolved issues can be included."""
        mock_response = MagicMock()
        mock_response.read.return_value = (
            b'[{"id":"1","idReadable":"R-1","summary":"Resolved","resolved":12345,"project":{"name":"P"}},'
            b'{"id":"2","idReadable":"O-1","summary":"Open","resolved":null,"project":{"name":"P"}}]'
        )
        mock_urlopen.return_value.__enter__.return_value = mock_response

        issues = self.client._search_issues_paginated("#Unresolved", include_resolved=True)
        self.assertEqual(len(issues), 2)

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
            self.client.get_my_open_tasks()

    @patch("urllib.request.urlopen")
    def test_connection_error(self, mock_urlopen):
        from urllib.error import URLError
        mock_urlopen.side_effect = URLError("No connection")
        with self.assertRaises(YouTrackConnectionError):
            self.client.get_my_open_tasks()


if __name__ == "__main__":
    unittest.main()
