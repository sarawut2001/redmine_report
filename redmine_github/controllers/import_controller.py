from __future__ import annotations

import math
from collections import defaultdict
from dataclasses import dataclass, replace

from redmine_github.config import ConfigError, load_redmine_config
from redmine_github.models import Commit, IssueDraft
from redmine_github.services.git_service import read_commits
from redmine_github.views.cli_view import (
    print_created,
    print_dry_run,
    print_no_commits,
    print_skipped_existing,
    print_skipped_time_entry,
)

MAX_DAILY_SPENT_HOURS = 8.0
SPENT_HOUR_UNIT = 0.25


@dataclass(frozen=True)
class ImportOptions:
    repo: str
    since: str
    until: str
    limit: int
    author: str
    project_id: int
    tracker_id: int | None
    parent_issue_id: int | None
    assigned_to_id: int | None
    status_id: int | None
    done_ratio: int | None
    estimated_hours: float | None
    spent_hours: float | None
    activity_id: int | None
    ai_score_field_id: int | None
    prefix: str
    post: bool


def has_any(text: str, words: list[str]) -> bool:
    return any(word in text for word in words)


def rounded_half_hour(value: float) -> float:
    if value <= 0.25:
        return 0.25
    return round(value * 2) / 2


def size_bonus(commit: Commit) -> float:
    changed_lines = commit.insertions + commit.deletions
    if commit.files_changed > 20 or changed_lines > 1500:
        return 4.0
    if commit.files_changed > 10 or changed_lines > 700:
        return 2.0
    if commit.files_changed > 5 or changed_lines > 250:
        return 1.0
    if commit.files_changed > 2 or changed_lines > 80:
        return 0.5
    return 0.0


def risk_bonus(text: str, path_text: str) -> float:
    high_risk_words = [
        "auth",
        "security",
        "permission",
        "role",
        "scope",
        "migration",
        "schema",
        "database",
        "config",
        "deploy",
        "infrastructure",
        "สิทธิ์",
        "ยืนยันตัวตน",
        "ความปลอดภัย",
        "ฐานข้อมูล",
        "โครงสร้าง",
        "ตั้งค่า",
    ]
    medium_risk_words = [
        "api",
        "docker",
        "mail",
        "email",
        "notification",
        "dashboard",
        "report",
        "seed",
        "cache",
        "storage",
        "session",
        "validation",
        "เมล",
        "อีเมล",
        "แจ้งเตือน",
        "รายงาน",
        "แคช",
        "ตรวจสอบ",
    ]
    if has_any(text, high_risk_words) or has_any(
        path_text,
        ["migration", "schema", "auth", "permission", "config", "deploy"],
    ):
        return 1.5
    if has_any(text, medium_risk_words) or has_any(
        path_text,
        ["api", "docker", "mail", "notification", "cache", "storage"],
    ):
        return 1.0
    return 0.0


def is_trivial_subject(subject: str) -> bool:
    if subject.startswith("merge branch"):
        return True
    if subject in {"up", "update", "up date"}:
        return True
    return False


def base_hours(subject: str, text: str) -> float:
    if has_any(subject, ["typo", "readme", "docs", "comment", "format", "ข้อความ", "คำผิด"]):
        return 0.5
    if has_any(
        text,
        [
            "architecture",
            "enterprise",
            "multi-day",
            "infrastructure",
            "platform",
            "ทั้งระบบ",
            "หลายหน้าหลัก",
            "โครงสร้างโปรเจกต์",
        ],
    ):
        return 8.0
    if has_any(
        text,
        [
            "integration",
            "workflow",
            "migration",
            "migrate",
            "permission",
            "scope",
            "auth",
            "security",
            "database",
            "schema",
            "config",
            "deploy",
            "สิทธิ์",
            "ยืนยันตัวตน",
            "ความปลอดภัย",
            "ฐานข้อมูล",
            "ตั้งค่า",
        ],
    ):
        return 5.0
    if has_any(
        text,
        [
            "refactor",
            "dashboard",
            "report",
            "api",
            "notification",
            "mail",
            "email",
            "docker",
            "seed",
            "cache",
            "storage",
            "session",
            "ปรับปรุง",
            "แยก",
            "รวม",
            "แจ้งเตือน",
            "รายงาน",
            "เมล",
            "อีเมล",
            "แคช",
        ],
    ):
        return 4.0
    if has_any(
        text,
        [
            "feature",
            "add",
            "module",
            "component",
            "dialog",
            "table",
            "form",
            "filter",
            "dropdown",
            "เพิ่ม",
            "พัฒนา",
            "ทำระบบ",
            "โมดูล",
            "คอมโพเนนต์",
            "ตัวกรอง",
        ],
    ):
        return 3.0
    if has_any(
        text,
        [
            "fix",
            "bug",
            "support",
            "validation",
            "edge case",
            "แก้",
            "แก้ไข",
            "แก้บัค",
            "บัค",
            "กันเคส",
            "ตรวจสอบ",
        ],
    ):
        return 2.0
    if has_any(
        text,
        [
            "ui",
            "design",
            "layout",
            "responsive",
            "sidebar",
            "viewport",
            "style",
            "background",
            "ปุ่ม",
            "หน้า",
        ],
    ):
        return 1.5
    return 1.0


def commit_gap_cap(commit: Commit) -> float | None:
    if commit.minutes_since_previous_same_day is None:
        return None
    changed_lines = commit.insertions + commit.deletions
    if commit.files_changed > 10 or changed_lines > 700:
        return None
    if commit.minutes_since_previous_same_day <= 30:
        return 2.0
    if commit.minutes_since_previous_same_day <= 90:
        return 3.0
    if commit.minutes_since_previous_same_day <= 240:
        return 5.0
    return None


def estimate_hours(commit: Commit) -> float:
    subject = commit.subject.casefold()
    if is_trivial_subject(subject.strip()):
        return 0.25
    text = f"{commit.subject} {commit.body}".casefold()
    path_text = " ".join(commit.changed_paths).casefold()
    classification_text = text if subject.strip() in {"update", "up"} else subject
    base = base_hours(subject, classification_text)
    total = base + size_bonus(commit) + risk_bonus(f"{subject} {path_text}", path_text)
    cap = 16.0 if base >= 8.0 or commit.files_changed > 20 or commit.insertions + commit.deletions > 1500 else 12.0
    if base <= 0.5:
        cap = min(cap, 2.0)
    gap_cap = commit_gap_cap(commit)
    if gap_cap is not None:
        cap = min(cap, gap_cap)
    return rounded_half_hour(min(total, cap))


def score_commit(commit: Commit) -> int:
    text = f"{commit.subject} {commit.body}".casefold()
    score = 25
    if any(word in text for word in ["feature", "refactor", "integration", "api"]):
        score += 10
    if commit.body or len(commit.subject) > 40:
        score += 10
    if any(word in text for word in ["security", "migration", "production", "database", "deploy"]):
        score += 5
    return min(score, 50)


def format_hours(value: float) -> str:
    rounded = round(value, 2)
    if rounded.is_integer():
        return str(int(rounded))
    return f"{rounded:.2f}".rstrip("0").rstrip(".")


def estimate_ai_hours(estimated_hours: float, ai_percent: int) -> float | None:
    if estimated_hours <= 1:
        return None
    raw_hours = estimated_hours * ai_percent / 100
    rounded_hours = round(raw_hours)
    if rounded_hours >= estimated_hours:
        rounded_hours = int(estimated_hours) - 1
    ai_hours = float(max(1, rounded_hours))
    return ai_hours if ai_hours < estimated_hours else None


def estimate_spent_hours(estimated_hours: float, ai_hours: float | None) -> float:
    if ai_hours is None:
        return estimated_hours
    return max(0.25, round(estimated_hours - ai_hours, 2))


def cap_daily_spent_hours(
    commit_drafts: list[tuple[Commit, IssueDraft]],
    max_daily_hours: float = MAX_DAILY_SPENT_HOURS,
) -> list[tuple[Commit, IssueDraft]]:
    by_date: dict[str, list[int]] = defaultdict(list)
    capped = list(commit_drafts)
    for index, (commit, _draft) in enumerate(capped):
        by_date[commit.date].append(index)

    max_units = int(max_daily_hours / SPENT_HOUR_UNIT)
    for indexes in by_date.values():
        total = sum(capped[index][1].spent_hours or 0 for index in indexes)
        if total <= max_daily_hours:
            continue

        positive_indexes = [index for index in indexes if (capped[index][1].spent_hours or 0) > 0]
        allocations: list[tuple[int, int, float]] = []
        used_units = 0
        for index in positive_indexes:
            spent_hours = capped[index][1].spent_hours or 0
            raw_units = spent_hours / total * max_units
            base_units = math.floor(raw_units)
            allocations.append((index, base_units, raw_units - base_units))
            used_units += base_units

        remaining_units = max_units - used_units
        boosted_indexes = {
            index
            for index, _base_units, _remainder in sorted(
                allocations,
                key=lambda item: item[2],
                reverse=True,
            )[:remaining_units]
        }

        unit_by_index = {
            index: base_units + (1 if index in boosted_indexes else 0)
            for index, base_units, _remainder in allocations
        }
        for index in indexes:
            commit, draft = capped[index]
            spent_hours = unit_by_index.get(index, 0) * SPENT_HOUR_UNIT
            capped[index] = (commit, replace(draft, spent_hours=spent_hours))

    return capped


def draft_commits(commits: list[Commit], options: ImportOptions) -> list[tuple[Commit, IssueDraft]]:
    return cap_daily_spent_hours([(commit, draft_from_commit(commit, options)) for commit in commits])


def draft_from_commit(commit: Commit, options: ImportOptions) -> IssueDraft:
    ai_percent = score_commit(commit)
    estimated_hours = options.estimated_hours or estimate_hours(commit)
    ai_hours = estimate_ai_hours(estimated_hours, ai_percent)
    spent_hours = options.spent_hours or estimate_spent_hours(estimated_hours, ai_hours)
    ai_score_line = (
        f"AI Score: {format_hours(ai_hours)} hours ({ai_percent}%)"
        if ai_hours is not None
        else "AI Score: omitted because estimated hours is too low"
    )
    return IssueDraft(
        subject=f"{options.prefix}{commit.subject}"[:255],
        description="\n".join(
            part
            for part in [
                f"Git commit: {commit.sha}",
                f"Commit date: {commit.date}",
                ai_score_line,
                "",
                commit.body,
            ]
            if part
        ),
        note=commit.body,
        parent_issue_id=options.parent_issue_id,
        assigned_to_id=options.assigned_to_id,
        status_id=options.status_id,
        done_ratio=100 if options.done_ratio is None else options.done_ratio,
        estimated_hours=estimated_hours,
        spent_hours=spent_hours,
        ai_score=ai_hours,
        custom_fields=(
            [{"id": options.ai_score_field_id, "value": format_hours(ai_hours)}]
            if options.ai_score_field_id and ai_hours is not None
            else None
        ),
    )


def import_issues(options: ImportOptions) -> int:
    if not options.project_id:
        raise ConfigError("Missing --project-id or REDMINE_PROJECT_ID")
    if options.spent_hours and not options.activity_id:
        raise ConfigError("Missing --activity-id or REDMINE_ACTIVITY_ID for spent time")

    commits = read_commits(options.repo, options.since, options.until, options.limit, options.author)
    if not commits:
        print_no_commits()
        return 0

    redmine = None
    if options.post:
        from redmine_github.services.redmine_service import RedmineService

        redmine = RedmineService(load_redmine_config())
        if options.assigned_to_id is None:
            options = ImportOptions(**{**options.__dict__, "assigned_to_id": redmine.current_user_id()})
        if options.status_id is None:
            options = ImportOptions(**{**options.__dict__, "status_id": redmine.closed_status_id()})
    for commit, draft in draft_commits(commits, options):
        if not options.post:
            print_dry_run(draft)
            continue
        assert redmine is not None
        existing_issue = redmine.find_issue_by_commit(options.project_id, commit.sha)
        if existing_issue:
            print_skipped_existing(existing_issue, draft)
            continue
        issue = redmine.create_issue(options.project_id, draft, options.tracker_id)
        redmine.update_issue(
            issue_id=int(issue["id"]),
            status_id=draft.status_id,
            done_ratio=draft.done_ratio,
            notes=draft.note,
        )
        if draft.spent_hours and options.activity_id:
            if draft.spent_hours < 0.5:
                print_skipped_time_entry(issue, "hours below Redmine minimum 0.5")
            else:
                try:
                    redmine.create_time_entry(
                        issue_id=int(issue["id"]),
                        hours=draft.spent_hours,
                        activity_id=options.activity_id,
                        spent_on=commit.date,
                        comments=draft.subject,
                    )
                except RuntimeError as exc:
                    print_skipped_time_entry(issue, str(exc))
        print_created(issue, draft)
    return 0
