# Git to Redmine Issue Importer

A Python CLI that turns commits from a local Git repository into Redmine issues. Preview a batch, narrow it by date or author, and check for existing issues by commit SHA when posting.

![Python](https://img.shields.io/badge/CLI-Python-3776AB?logo=python&logoColor=white) ![Redmine](https://img.shields.io/badge/API-Redmine-B32024?logo=redmine&logoColor=white) ![Docker](https://img.shields.io/badge/Image-Docker-2496ED?logo=docker&logoColor=white)

## Quick start

With Git installed and a Python virtual environment active, clone the project and install its dependencies:

```bash
git clone https://github.com/sarawut2001/redmine_report.git
cd redmine_report
python3 -m pip install -r requirements.txt
```

Preview up to three commits from a local repository. The project ID is required in dry-run mode, so use a placeholder such as `1` for a local preview.

```bash
python3 main.py --repo /path/to/local/repo --project-id 1 --limit 3
```

Example output from a sample Git repository:

```text
DRY RUN: [git] Add sample reporting summary
```

Dry run reads local Git history and prints draft subjects. It requires no Redmine API key. Use `--since` and `--until` for a date window, `--author` to filter by Git author, and `python3 main.py --help` for the full list of options.

## How it works

```mermaid
flowchart LR
    A["Local Git history"] --> B["Filter commits and draft issues"]
    B -->|Default| C["Preview in the terminal"]
    B -->|--post| D["Check commit SHA in Redmine"]
    D -->|New commit| E["Create issue"]
    D -->|Existing issue| F["Skip commit"]
```

Each issue draft includes the commit SHA and date. If the commit has a message body, the importer includes it in the issue description and adds it as a note when posting.

## Post to Redmine

Copy [`.env.example`](.env.example) to `.env` and set the connection and project details. Each operator should use their own API key.

```bash
cp .env.example .env
```

| Setting | Purpose |
| --- | --- |
| `REDMINE_BASE_URL` and `REDMINE_API_KEY` | Redmine connection for posting |
| `REDMINE_PROJECT_ID` or `--project-id` | Numeric project ID, required for both preview and posting |
| `REDMINE_TRACKER_ID` | Optional tracker for new issues |
| `REDMINE_ASSIGNED_TO_ID` | Optional assignee. Defaults to the API key owner. |
| `REDMINE_STATUS_ID` and `REDMINE_DONE_RATIO` | Issue status and completion. Defaults to `Closed` and `100%`. |
| `REDMINE_ESTIMATED_HOURS` and `REDMINE_SPENT_HOURS` | Optional overrides for the time estimates |
| `REDMINE_ACTIVITY_ID` | Activity for posting time entries. Entries below `0.5` hours are skipped. |

After reviewing the preview, add `--post` to create issues in the configured project:

```bash
python3 main.py --repo /path/to/local/repo --limit 3 --post
```

Estimated hours are derived from commit keywords unless overridden. To store the rule-based `AI Score` in a Redmine custom field, set `REDMINE_AI_SCORE_FIELD_ID`.

## Run with Docker

The [Dockerfile](Dockerfile) packages the CLI with Python 3.12 and Git. Mount the source Git repository read-only for a preview:

```bash
docker build -t redmine-report .
docker run --rm --user "$(id -u):$(id -g)" \
  -v "/path/to/local/repo:/repo:ro" redmine-report \
  --repo /repo --project-id 1 --limit 3
```

For posting from Docker, add `--env-file .env` to the Docker options and `--post` to the CLI arguments.

## Tests

Run the [local checks](tests.py) for issue drafts, time estimates, and CLI messages:

```bash
python3 tests.py
```
