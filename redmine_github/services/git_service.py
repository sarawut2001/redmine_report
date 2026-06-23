from __future__ import annotations

import subprocess
from datetime import datetime

from redmine_github.models import Commit


def read_commit_stats(repo: str, sha: str) -> tuple[int, int, int, tuple[str, ...]]:
    output = subprocess.check_output(
        ["git", "-C", repo, "show", "--format=", "--numstat", sha],
        text=True,
    )
    insertions = 0
    deletions = 0
    paths: list[str] = []
    for line in output.splitlines():
        parts = line.split("\t", 2)
        if len(parts) != 3:
            continue
        added, removed, path = parts
        paths.append(path)
        if added.isdigit():
            insertions += int(added)
        if removed.isdigit():
            deletions += int(removed)
    return len(paths), insertions, deletions, tuple(paths)


def parse_git_datetime(value: str) -> datetime | None:
    if not value:
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None


def read_commits(
    repo: str,
    since: str = "",
    until: str = "",
    limit: int = 0,
    author: str = "",
) -> list[Commit]:
    command = [
        "git",
        "-C",
        repo,
        "log",
        "--reverse",
        "--pretty=format:%h%x1f%H%x1f%cs%x1f%cI%x1f%s%x1f%b%x1e",
    ]
    if limit:
        command.insert(4, f"-n{limit}")
    if since:
        command.append(f"--since={since}")
    if until:
        command.append(f"--until={until}")
    if author:
        command.append(f"--author={author}")

    output = subprocess.check_output(command, text=True).strip("\x1e\n")
    commits: list[Commit] = []
    previous_by_date: dict[str, datetime] = {}
    for record in output.split("\x1e"):
        if not record.strip():
            continue
        short_sha, sha, date, committed_at, subject, body = (record.strip("\n").split("\x1f", 5) + [""])[:6]
        files_changed, insertions, deletions, changed_paths = read_commit_stats(repo, sha)
        committed_datetime = parse_git_datetime(committed_at)
        previous_datetime = previous_by_date.get(date)
        minutes_since_previous = None
        if committed_datetime is not None:
            if previous_datetime is not None:
                minutes_since_previous = max(0, int((committed_datetime - previous_datetime).total_seconds() // 60))
            previous_by_date[date] = committed_datetime
        commits.append(
            Commit(
                short_sha=short_sha,
                sha=sha,
                date=date,
                subject=subject.strip(),
                body=body.strip(),
                files_changed=files_changed,
                insertions=insertions,
                deletions=deletions,
                changed_paths=changed_paths,
                committed_at=committed_at,
                minutes_since_previous_same_day=minutes_since_previous,
            )
        )
    return commits
