"""Minimal stand-in for a ticketing system API (e.g. Jira).

The production version searched tickets through the Jira API with a JQL query.
Here the same kind of search runs over a local JSON file, so the project runs
anywhere without credentials.
"""

from __future__ import annotations

import json
from pathlib import Path


class MockTicketClient:
    def __init__(self, tickets_file: Path) -> None:
        self.tickets = json.loads(Path(tickets_file).read_text(encoding="utf-8"))

    def search_issues(self, project: str, status: str, issue_type: str, max_results: int = 300) -> list[dict]:
        """Like JQL: project = X AND status = "Y" AND issuetype = Z ORDER BY updated."""
        hits = [
            t for t in self.tickets
            if t["project"] == project and t["status"] == status and t["issue_type"] == issue_type
        ]
        return sorted(hits, key=lambda t: t["updated"])[:max_results]
