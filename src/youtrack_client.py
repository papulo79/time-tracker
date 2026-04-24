"""YouTrack REST API client using only stdlib (urllib)."""

import json
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from datetime import datetime
from typing import List, Optional


@dataclass
class YouTrackIssue:
    id: str  # internal ID
    id_readable: str  # e.g. "PROJ-123"
    summary: str
    project_name: str


class YouTrackError(Exception):
    """Base exception for YouTrack API errors."""
    pass


class YouTrackAuthError(YouTrackError):
    """Invalid token or insufficient permissions."""
    pass


class YouTrackConnectionError(YouTrackError):
    """Network or connection error."""
    pass


class YouTrackClient:
    def __init__(self, base_url: str, token: str):
        self.base_url = base_url.rstrip("/")
        self.token = token

    def _request(
        self,
        method: str,
        path: str,
        data: Optional[dict] = None,
        timeout: int = 15,
    ) -> dict:
        """Make an authenticated request to YouTrack API."""
        url = f"{self.base_url}/api{path}"
        headers = {
            "Authorization": f"Bearer {self.token}",
            "Accept": "application/json",
        }
        body = None
        if data is not None:
            body = json.dumps(data).encode("utf-8")
            headers["Content-Type"] = "application/json"

        req = urllib.request.Request(url, data=body, headers=headers, method=method)

        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            if e.code == 401:
                raise YouTrackAuthError("Invalid or expired token") from e
            if e.code == 403:
                raise YouTrackAuthError("Insufficient permissions") from e
            if e.code == 404:
                raise YouTrackError(f"Resource not found: {path}") from e
            raise YouTrackError(f"HTTP {e.code}: {e.reason}") from e
        except urllib.error.URLError as e:
            raise YouTrackConnectionError(f"Cannot connect to {self.base_url}") from e
        except TimeoutError as e:
            raise YouTrackConnectionError("Request timed out") from e

    def get_my_open_issues(self) -> List[YouTrackIssue]:
        """Fetch issues assigned to the authenticated user.

        Returns all issues assigned to the user regardless of state,
        excluding only those in the final 'Done' state.
        """
        query = "for: me -#Done"
        fields = "id,idReadable,summary,project(name)"
        path = f"/issues?query={urllib.parse.quote(query)}&fields={urllib.parse.quote(fields)}&$top=200"

        result = self._request("GET", path)
        issues = []
        for item in result:
            project_name = ""
            if item.get("project"):
                project_name = item["project"].get("name", "")
            issues.append(
                YouTrackIssue(
                    id=item["id"],
                    id_readable=item["idReadable"],
                    summary=item.get("summary", ""),
                    project_name=project_name,
                )
            )
        # Sort alphabetically by issue ID (e.g. PR-51, PR-52, SOP-27)
        issues.sort(key=lambda i: i.id_readable)
        return issues

    def add_work_item(
        self,
        issue_id: str,
        minutes: int,
        description: str,
        date: Optional[datetime] = None,
    ) -> dict:
        """Add a work item (time tracking) to an issue.
        
        Args:
            issue_id: The internal issue ID (not idReadable)
            minutes: Duration in minutes
            description: Work description
            date: Date of the work item (defaults to today)
        """
        if date is None:
            date = datetime.now()
        # YouTrack expects timestamp in milliseconds
        timestamp_ms = int(date.timestamp() * 1000)

        path = f"/issues/{issue_id}/timeTracking/workItems?fields=id,duration(minutes,presentation)"
        data = {
            "duration": {"minutes": minutes},
            "date": timestamp_ms,
            "text": description,
        }
        return self._request("POST", path, data=data)


def parse_duration(text: str) -> int:
    """Parse duration string like '2h 45m', '1h', '30m' into minutes.
    
    Returns:
        Total minutes as integer
    
    Raises:
        ValueError: If format is invalid
    """
    text = text.strip().lower().replace(" ", "")
    if not text:
        raise ValueError("Empty duration")
    
    total = 0
    # Match patterns like "2h", "45m", "2h45m", "2h30m"
    hour_match = re.search(r'(\d+)h', text)
    minute_match = re.search(r'(\d+)m', text)
    
    if hour_match:
        total += int(hour_match.group(1)) * 60
    if minute_match:
        total += int(minute_match.group(1))
    
    if total == 0:
        # Try parsing as plain number (assume minutes)
        try:
            total = int(text)
        except ValueError:
            raise ValueError(f"Invalid duration format: '{text}'. Use format like '2h 45m', '1h', '30m'")
    
    return total


def format_duration(minutes: int) -> str:
    """Format minutes into human-readable string like '2h 45m'."""
    hours = minutes // 60
    mins = minutes % 60
    if hours > 0 and mins > 0:
        return f"{hours}h {mins}m"
    elif hours > 0:
        return f"{hours}h"
    else:
        return f"{mins}m"
