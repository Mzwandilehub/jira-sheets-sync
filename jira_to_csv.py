"""
jira_to_csv.py
──────────────
Sync Jira issues to a CSV file, with optional filtering by sprint or
recent activity, and optional flagging of tickets assigned to a known
list of testers.

Designed for QA teams that want to track ticket status outside Jira
(e.g. in Google Sheets, Excel, or downstream pipelines) without paying
for a paid integration.

Usage:
    # Last 30 days of activity in the configured project
    python jira_to_csv.py

    # Specific sprint
    python jira_to_csv.py --sprint "Sprint 12"

    # Override project key at runtime
    python jira_to_csv.py --project "PROJ"
"""

from __future__ import annotations

import argparse
import csv
import json
import logging
import os
import sys
from pathlib import Path
from typing import Any

import requests
from dotenv import load_dotenv

# ─────────────────────────────────────────────
# CONFIG — loaded from .env (never hardcode credentials)
# ─────────────────────────────────────────────

load_dotenv()

JIRA_DOMAIN      = os.environ.get("JIRA_DOMAIN", "your-domain.atlassian.net")
JIRA_EMAIL       = os.environ.get("JIRA_EMAIL", "")
JIRA_API_TOKEN   = os.environ.get("JIRA_API_TOKEN", "")
JIRA_PROJECT_KEY = os.environ.get("JIRA_PROJECT_KEY", "PROJ")
JIRA_SPRINT      = os.environ.get("JIRA_SPRINT", "").strip()
SPRINT_FIELD_ID  = os.environ.get("SPRINT_FIELD_ID", "customfield_10020")
OUTPUT_FILE      = os.environ.get("OUTPUT_FILE", "jira_sync.csv")
TESTERS_FILE     = os.environ.get("TESTERS_FILE", "testers.json")
REQUEST_TIMEOUT  = 30  # seconds

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(message)s",
    datefmt="%H:%M:%S",
)
logger = logging.getLogger("jira-sync")

# ─────────────────────────────────────────────
# TESTER RESOLUTION
# ─────────────────────────────────────────────

def load_testers(path: str) -> list[str]:
    """Load known tester names from a JSON file. Returns empty list if missing."""
    if not Path(path).exists():
        logger.info("No testers file at %s — tester column will be empty.", path)
        return []
    with open(path, encoding="utf-8") as f:
        data = json.load(f)
    return data.get("testers", [])


def resolve_tester(assignee_name: str, known_testers: list[str]) -> str:
    """Return the assignee name if they match a known tester, else empty string."""
    if not assignee_name or not known_testers:
        return ""
    lower = assignee_name.lower()
    for name in known_testers:
        if name.lower() in lower:
            return assignee_name
    return ""

# ─────────────────────────────────────────────
# JIRA HELPERS
# ─────────────────────────────────────────────

def get_sprint_name(sprint_field: list[dict[str, Any]] | None) -> str:
    """
    Extract the active (or most recent) sprint name from the sprint custom field.

    Jira returns a list of sprint objects per issue. Pick the active one if
    present, otherwise fall back to the last sprint in the list.
    """
    if not sprint_field:
        return ""
    for sprint in sprint_field:
        if isinstance(sprint, dict) and sprint.get("state", "").lower() == "active":
            return sprint.get("name", "")
    last = sprint_field[-1] if isinstance(sprint_field[-1], dict) else None
    return last.get("name", "") if last else ""


def build_jql(project_key: str, sprint: str) -> str:
    """Build the JQL query for either a named sprint or the last 30 days."""
    projects = ", ".join(f'"{p.strip()}"' for p in project_key.split(","))
    if sprint:
        return f'project in ({projects}) AND sprint = "{sprint}" ORDER BY updated DESC'
    return f"project in ({projects}) AND updated >= -30d ORDER BY updated DESC"


def fetch_jira_issues(project_key: str, sprint: str, testers: list[str]) -> list[dict[str, str]]:
    """Fetch issues matching the JQL via the Jira REST API, with pagination."""
    jql = build_jql(project_key, sprint)
    url = f"https://{JIRA_DOMAIN}/rest/api/3/search/jql"
    auth = (JIRA_EMAIL, JIRA_API_TOKEN)
    headers = {"Accept": "application/json"}

    issues: list[dict[str, str]] = []
    next_page_token: str | None = None

    while True:
        params: dict[str, Any] = {
            "jql": jql,
            "maxResults": 100,
            "fields": f"summary,status,assignee,reporter,{SPRINT_FIELD_ID}",
        }
        if next_page_token:
            params["nextPageToken"] = next_page_token

        resp = requests.get(url, auth=auth, headers=headers, params=params, timeout=REQUEST_TIMEOUT)
        resp.raise_for_status()
        data = resp.json()

        for issue in data.get("issues", []):
            f = issue.get("fields", {})
            assignee_name = (f.get("assignee") or {}).get("displayName", "")
            reporter = f.get("reporter") or {}
            sprint_name = get_sprint_name(f.get(SPRINT_FIELD_ID))

            issues.append({
                "Ticket ID":       issue.get("key", ""),
                "Summary":         f.get("summary", ""),
                "Status":          (f.get("status") or {}).get("name", ""),
                "Sprint":          sprint_name,
                "Author":          reporter.get("displayName", ""),
                "Assignee/Tester": assignee_name,
                "Tester":          resolve_tester(assignee_name, testers),
                "Notes":           "",
            })

        logger.info("Fetched %d issues so far", len(issues))

        if data.get("isLast", True):
            break
        next_page_token = data.get("nextPageToken")
        if not next_page_token:
            break

    return issues

# ─────────────────────────────────────────────
# OUTPUT
# ─────────────────────────────────────────────

def write_csv(issues: list[dict[str, str]], output_file: str) -> None:
    """Write fetched issues to CSV. Exits gracefully if the file is locked."""
    columns = [
        "Ticket ID", "Summary", "Status", "Sprint",
        "Author", "Assignee/Tester", "Tester", "Notes",
    ]
    parent = Path(output_file).parent
    if str(parent) and parent != Path("."):
        parent.mkdir(parents=True, exist_ok=True)
    try:
        with open(output_file, "w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=columns)
            writer.writeheader()
            writer.writerows(issues)
    except PermissionError:
        logger.error("Could not save %s — file is open in another program.", output_file)
        sys.exit(1)

# ─────────────────────────────────────────────
# CLI
# ─────────────────────────────────────────────

def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Sync Jira issues to CSV.")
    parser.add_argument("--sprint", default=JIRA_SPRINT,
                        help="Sprint name (overrides JIRA_SPRINT env var).")
    parser.add_argument("--project", default=JIRA_PROJECT_KEY,
                        help="Project key (overrides JIRA_PROJECT_KEY env var).")
    parser.add_argument("--output", default=OUTPUT_FILE,
                        help="Output CSV path (default: jira_sync.csv).")
    return parser.parse_args()


def main() -> None:
    args = parse_args()

    if not JIRA_EMAIL or not JIRA_API_TOKEN:
        logger.error("Missing JIRA_EMAIL or JIRA_API_TOKEN — set them in .env or environment.")
        sys.exit(1)

    label = f"sprint: {args.sprint}" if args.sprint else "last 30 days"
    logger.info("Jira → CSV export (%s) on project %s", label, args.project)

    testers = load_testers(TESTERS_FILE)
    issues = fetch_jira_issues(args.project, args.sprint, testers)
    logger.info("Fetched %d issues total", len(issues))

    write_csv(issues, args.output)
    logger.info("Saved to %s", args.output)
    logger.info("Next: import %s into Google Sheets via File → Import.", args.output)


if __name__ == "__main__":
    main()