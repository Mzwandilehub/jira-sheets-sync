# jira-sheets-sync

> Sync Jira issues to CSV for QA teams that need ticket visibility outside Jira — without paying for an integration.

A lightweight Python CLI that pulls Jira issues via the REST API, filters by sprint or recent activity, flags tickets assigned to known testers, and writes the result to a CSV that imports cleanly into Google Sheets, Excel, or downstream pipelines.

## Why this exists

QA teams often need ticket data in places Jira can't reach: a shared Google Sheet for sprint planning, a CSV consumed by a reporting pipeline, an Excel snapshot for stakeholder review. Paid Jira-to-Sheets integrations exist, but they're overkill when the requirement is a simple, reproducible export controlled by the QA team itself.

This tool gives you that — a single Python script, configurable via environment variables or CLI flags, with predictable output and no third-party services beyond the Jira API itself.

## Features

- **Sprint or recent-activity filtering** — pull a named sprint or the last 30 days
- **Multi-project support** — comma-separated project keys in one query
- **Tester resolution** — flag tickets assigned to a configurable list of known testers in a dedicated column
- **Pagination handled** — uses Jira's `nextPageToken` API correctly; no missing tickets on large queries
- **CLI flags or env vars** — same parameters can be set in `.env` or overridden at runtime
- **Safe defaults** — missing credentials fail fast with a clear error
- **No secrets in code** — credentials and tester names live in gitignored files

## Installation

Requires Python 3.10+.

```bash
git clone https://github.com/Mzwandilehub/jira-sheets-sync.git
cd jira-sheets-sync
pip install -r requirements.txt
```

## Configuration

Copy the example config and fill in your values:

```bash
cp .env.example .env
cp testers.example.json testers.json
```

Edit `.env`:

```
JIRA_DOMAIN=your-domain.atlassian.net
JIRA_EMAIL=you@example.com
JIRA_API_TOKEN=your-api-token
JIRA_PROJECT_KEY=PROJ
```

Generate a Jira API token at: https://id.atlassian.com/manage-profile/security/api-tokens

Edit `testers.json` with the display names of testers you want flagged in the output:

```json
{
  "testers": ["Alice Smith", "Bob Jones"]
}
```

## Usage

```bash
# Pull the last 30 days of activity in the configured project
python jira_to_csv.py

# Pull a specific sprint
python jira_to_csv.py --sprint "Sprint 12"

# Override the project at runtime
python jira_to_csv.py --project "PROJ"

# Custom output path
python jira_to_csv.py --output reports/sprint12.csv
```

Output goes to `jira_sync.csv` in the current directory by default.

## Sample output

The CSV produces eight columns:

| Ticket ID | Summary | Status | Sprint | Author | Assignee/Tester | Tester | Notes |
|-----------|---------|--------|--------|--------|-----------------|--------|-------|
| PROJ-101 | Verify checkout flow | In Progress | Sprint 12 | Alice Smith | Bob Jones | Bob Jones | |
| PROJ-102 | Fix login redirect | Done | Sprint 12 | Carol Lee | Alice Smith | Alice Smith | |

Import into Google Sheets via **File → Import → Upload**.

## Project structure

```
jira-sheets-sync/
├── jira_to_csv.py          # Main script
├── requirements.txt        # Python dependencies
├── .env.example            # Configuration template
├── testers.example.json    # Tester list template
├── .gitignore
└── README.md
```

## Configuration reference

| Variable | Default | Description |
|----------|---------|-------------|
| `JIRA_DOMAIN` | `your-domain.atlassian.net` | Your Atlassian Cloud domain |
| `JIRA_EMAIL` | *(required)* | Email associated with your Atlassian account |
| `JIRA_API_TOKEN` | *(required)* | API token from Atlassian |
| `JIRA_PROJECT_KEY` | `PROJ` | Project key(s), comma-separated for multi-project |
| `JIRA_SPRINT` | *(empty)* | Specific sprint name; if empty, uses last 30 days |
| `SPRINT_FIELD_ID` | `customfield_10020` | Sprint custom field ID (varies by Jira instance) |
| `OUTPUT_FILE` | `jira_sync.csv` | CSV output path |
| `TESTERS_FILE` | `testers.json` | Path to tester list JSON |

## License

MIT — see [LICENSE](LICENSE).