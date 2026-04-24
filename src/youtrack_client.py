"""YouTrack REST API client using only stdlib (urllib)."""

import json
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass, field
from datetime import datetime
from typing import List, Optional, Dict, Any


@dataclass
class YouTrackIssue:
    id: str  # internal ID
    id_readable: str  # e.g. "PROJ-123"
    summary: str
    description: Optional[str] = None
    project_id: Optional[str] = None
    project_name: Optional[str] = None
    project_short_name: Optional[str] = None
    created: Optional[int] = None  # timestamp ms
    updated: Optional[int] = None  # timestamp ms
    resolved: Optional[int] = None  # timestamp ms, null if unresolved
    assignee_name: Optional[str] = None
    state_name: Optional[str] = None
    state_is_resolved: bool = False
    priority: Optional[str] = None
    reporter_name: Optional[str] = None
    custom_fields: Dict[str, Any] = field(default_factory=dict)

    @property
    def is_resolved(self) -> bool:
        """Determine if issue is resolved based on multiple signals."""
        if self.resolved is not None:
            return True
        if self.state_is_resolved:
            return True
        return False

    @property
    def display_label(self) -> str:
        """Short label for UI lists."""
        return f"{self.id_readable}  {self.summary}"

    @property
    def display_details(self) -> str:
        """Detailed label with state and project info."""
        parts = []
        if self.state_name:
            parts.append(f"Estado: {self.state_name}")
        if self.assignee_name:
            parts.append(f"Asignado: {self.assignee_name}")
        if self.project_short_name or self.project_name:
            parts.append(f"Proyecto: {self.project_short_name or self.project_name}")
        if parts:
            return f"{self.id_readable}  {self.summary}\n{' | '.join(parts)}"
        return self.display_label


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
    # Fields to request from YouTrack API
    ISSUE_FIELDS = (
        "id,idReadable,summary,description,created,updated,resolved,"
        "project(id,name,shortName),reporter(login,name),"
        "customFields(id,name,value(name,login,fullName,isResolved))"
    )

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
                raise YouTrackAuthError("Token inválido o expirado") from e
            if e.code == 403:
                raise YouTrackAuthError("Permisos insuficientes") from e
            if e.code == 400:
                body_text = ""
                try:
                    body_text = e.read().decode("utf-8")
                except Exception:
                    pass
                raise YouTrackError(f"Query inválida ({path}): {body_text}") from e
            if e.code == 404:
                raise YouTrackError(f"Recurso no encontrado: {path}") from e
            raise YouTrackError(f"HTTP {e.code}: {e.reason}") from e
        except urllib.error.URLError as e:
            raise YouTrackConnectionError(f"No se puede conectar a {self.base_url}") from e
        except TimeoutError as e:
            raise YouTrackConnectionError("Tiempo de espera agotado") from e

    def get_current_user(self) -> dict:
        """Verify token and return current user info."""
        return self._request("GET", "/users/me?fields=id,login,name,email")

    def _normalize_issue(self, item: dict) -> YouTrackIssue:
        """Convert raw YouTrack response into YouTrackIssue dataclass."""
        project = item.get("project") or {}
        reporter = item.get("reporter") or {}

        assignee_name = None
        state_name = None
        state_is_resolved = False
        priority = None
        custom_fields = {}

        for cf in item.get("customFields", []):
            cf_name = cf.get("name", "")
            cf_value = cf.get("value")
            custom_fields[cf_name] = cf_value

            if cf_name == "Assignee" and cf_value:
                if isinstance(cf_value, dict):
                    assignee_name = cf_value.get("fullName") or cf_value.get("login") or cf_value.get("name")
            elif cf_name == "State" and cf_value:
                if isinstance(cf_value, dict):
                    state_name = cf_value.get("name", "")
                    state_is_resolved = bool(cf_value.get("isResolved", False))
                elif isinstance(cf_value, str):
                    state_name = cf_value
            elif cf_name == "Priority" and cf_value:
                if isinstance(cf_value, dict):
                    priority = cf_value.get("name", "")
                elif isinstance(cf_value, str):
                    priority = cf_value

        return YouTrackIssue(
            id=item["id"],
            id_readable=item.get("idReadable", ""),
            summary=item.get("summary", ""),
            description=item.get("description"),
            project_id=project.get("id"),
            project_name=project.get("name"),
            project_short_name=project.get("shortName"),
            created=item.get("created"),
            updated=item.get("updated"),
            resolved=item.get("resolved"),
            assignee_name=assignee_name,
            state_name=state_name,
            state_is_resolved=state_is_resolved,
            priority=priority,
            reporter_name=reporter.get("name") or reporter.get("login"),
            custom_fields=custom_fields,
        )

    def _search_issues_paginated(
        self,
        query: str,
        top: int = 100,
        include_resolved: bool = False,
    ) -> List[YouTrackIssue]:
        """Search issues with automatic pagination."""
        skip = 0
        all_issues = []
        fields = self.ISSUE_FIELDS

        while True:
            params = urllib.parse.urlencode({
                "query": query,
                "fields": fields,
                "$top": top,
                "$skip": skip,
            })
            path = f"/issues?{params}"

            print(f"[YouTrack] GET {path}", file=sys.stderr)
            result = self._request("GET", path)

            if not result:
                break

            for item in result:
                issue = self._normalize_issue(item)
                # Defensive filter: exclude resolved unless explicitly requested
                if not include_resolved and issue.is_resolved:
                    continue
                all_issues.append(issue)

            if len(result) < top:
                break

            skip += top

        print(f"[YouTrack] Total issues fetched: {len(all_issues)}", file=sys.stderr)
        
        # Sort by id_readable for consistent UI ordering
        def _sort_key(issue: YouTrackIssue):
            # Extract numeric part from id_readable (e.g., "PR-52" -> ("PR", 52))
            parts = issue.id_readable.split("-")
            if len(parts) == 2 and parts[1].isdigit():
                return (parts[0], int(parts[1]))
            return (issue.id_readable, 0)
        
        all_issues.sort(key=_sort_key)
        return all_issues

    def get_my_open_tasks(self) -> List[YouTrackIssue]:
        """Fetch open tasks assigned to the authenticated user."""
        query = "for: me #Unresolved sort by: updated desc"
        return self._search_issues_paginated(query, include_resolved=False)

    def search_my_open_tasks(self, text: str) -> List[YouTrackIssue]:
        """Search within user's open tasks."""
        text = text.strip()
        if text:
            query = f"for: me #Unresolved {text} sort by: updated desc"
        else:
            query = "for: me #Unresolved sort by: updated desc"
        return self._search_issues_paginated(query, include_resolved=False)

    def search_global_open_tasks(self, text: str) -> List[YouTrackIssue]:
        """Search globally among unresolved tasks (may not be assigned to user)."""
        text = text.strip()
        if text:
            query = f"#Unresolved {text} sort by: updated desc"
        else:
            query = "#Unresolved sort by: updated desc"
        return self._search_issues_paginated(query, include_resolved=False)

    def search_advanced(self, query: str, include_resolved: bool = False) -> List[YouTrackIssue]:
        """Execute a raw YouTrack query."""
        return self._search_issues_paginated(query, include_resolved=include_resolved)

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
