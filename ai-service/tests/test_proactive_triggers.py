from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import pytest

from app.proactive.triggers import Suggestion, TaskSnapshot, select_suggestions

NOW = datetime(2026, 11, 30, 8, tzinfo=ZoneInfo("Asia/Ho_Chi_Minh"))


def test_daily_limit_and_trigger_conditions() -> None:
    tasks = [
        TaskSnapshot("late", "todo", NOW - timedelta(hours=1)),
        TaskSnapshot("soon", "in_progress", NOW + timedelta(hours=2)),
        TaskSnapshot("later", "todo", NOW + timedelta(hours=24)),
        TaskSnapshot("done", "done", NOW - timedelta(days=1)),
    ]
    assert select_suggestions(tasks, now=NOW, sent_today=0, last_sent={}) == [
        Suggestion("morning_plan"),
        Suggestion("overdue", "late"),
        Suggestion("due_soon", "soon"),
    ]
    assert select_suggestions(tasks, now=NOW, sent_today=3, last_sent={}) == []


def test_deduplication_and_daily_quota() -> None:
    tasks = [TaskSnapshot("one", "todo", NOW - timedelta(hours=1))]
    history = {
        ("morning_plan", None): NOW - timedelta(minutes=5),
        ("overdue", "one"): NOW - timedelta(hours=23),
    }
    assert select_suggestions(tasks, now=NOW, sent_today=1, last_sent=history) == []
    history[("overdue", "one")] = NOW - timedelta(hours=24)
    assert select_suggestions(tasks, now=NOW, sent_today=2, last_sent=history) == [
        Suggestion("overdue", "one")
    ]


def test_timezone_is_required() -> None:
    with pytest.raises(ValueError):
        select_suggestions([], now=NOW.replace(tzinfo=None), sent_today=0, last_sent={})


def test_closed_and_unknown_tasks_do_not_trigger_suggestions() -> None:
    tasks = [
        TaskSnapshot(status, status, NOW - timedelta(hours=1))
        for status in ("done", "completed", "canceled", "cancelled", "unknown")
    ]
    assert select_suggestions(tasks, now=NOW, sent_today=0, last_sent={}) == []


def test_open_status_can_trigger_a_suggestion() -> None:
    tasks = [TaskSnapshot("active", "open", NOW - timedelta(hours=1))]
    assert select_suggestions(tasks, now=NOW, sent_today=0, last_sent={}) == [
        Suggestion("morning_plan"),
        Suggestion("overdue", "active"),
    ]
