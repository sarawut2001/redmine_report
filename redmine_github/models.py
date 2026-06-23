from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Commit:
    short_sha: str
    sha: str
    date: str
    subject: str
    body: str
    files_changed: int = 0
    insertions: int = 0
    deletions: int = 0
    changed_paths: tuple[str, ...] = ()
    committed_at: str = ""
    minutes_since_previous_same_day: int | None = None


@dataclass(frozen=True)
class IssueDraft:
    subject: str
    description: str
    note: str = ""
    parent_issue_id: int | None = None
    assigned_to_id: int | None = None
    status_id: int | None = None
    done_ratio: int | None = None
    estimated_hours: float | None = None
    spent_hours: float | None = None
    ai_score: float | None = None
    custom_fields: list[dict[str, object]] | None = None
