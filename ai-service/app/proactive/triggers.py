from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, time, timedelta
from typing import Literal
from zoneinfo import ZoneInfo

Trigger = Literal["morning_plan", "overdue", "due_soon"]
VN_TZ = ZoneInfo("Asia/Ho_Chi_Minh")


@dataclass(frozen=True)
class TaskSnapshot:
    id: str
    status: str
    deadline: datetime | None = None


@dataclass(frozen=True)
class Suggestion:
    trigger: Trigger
    task_id: str | None = None


def select_suggestions(
    tasks: list[TaskSnapshot],
    *,
    now: datetime,
    sent_today: int,
    last_sent: dict[tuple[Trigger, str | None], datetime],
    daily_limit: int = 3,
    morning_time: time = time(7, 30),
) -> list[Suggestion]:
    """Choose due suggestions using caller-supplied per-user delivery history."""
    if now.tzinfo is None:
        raise ValueError("now must include a timezone")
    local_now = now.astimezone(VN_TZ)
    capacity = max(0, daily_limit - sent_today)
    if not capacity:
        return []

    # Only known active states qualify; closed or unknown states must not trigger reminders.
    open_tasks = [task for task in tasks if task.status in {"todo", "open", "in_progress"}]
    suggestions: list[Suggestion] = []
    last_morning = last_sent.get(("morning_plan", None))
    if (
        open_tasks
        and local_now.time().replace(tzinfo=None) >= morning_time
        and (last_morning is None or last_morning.astimezone(VN_TZ).date() != local_now.date())
    ):
        suggestions.append(Suggestion("morning_plan"))

    for task in open_tasks:
        if task.deadline is None:
            continue
        if task.deadline.tzinfo is None:
            raise ValueError("task deadline must include a timezone")
        if task.deadline < now:
            trigger: Trigger = "overdue"
        elif task.deadline < now + timedelta(hours=24):
            trigger = "due_soon"
        else:
            continue
        previous = last_sent.get((trigger, task.id))
        if previous is None or now - previous >= timedelta(hours=24):
            suggestions.append(Suggestion(trigger, task.id))

    return suggestions[:capacity]
