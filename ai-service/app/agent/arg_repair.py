"""Deterministic repair of small-model tool arguments from the user's own words.

Small models often paraphrase or mis-copy the text of a task ("gia hạn" -> "giam") and
guess deadline/priority conventions. This module restores the literal text and the
unambiguous time/priority phrases using code. It never adds a tool call and never touches
permission handling: the repaired arguments still go through schema validation and
`permission.check()` in `agent/loop.py::run_tool`. Off by default (`small_repair_args`).
"""

from __future__ import annotations

import re
import unicodedata
from datetime import datetime
from typing import Any

from app.agent.time_hints import resolve_priority, resolve_time

_PREFIX = re.compile(
    r"^(?:(?:thêm|tạo|lưu|đặt|tìm kiếm|tìm)\s+(?:công việc|việc|task|lời nhắc|nhắc nhở)"
    r"|nhắc\s+(?:tôi|mình)|nhắc nhở)\s+",
    re.IGNORECASE,
)
_SUFFIX = re.compile(
    r"(?:\s|,)+(?:(?:hạn|vào)\s+)?(?:hôm nay|ngày mai|ngày kia|(?:sáng|chiều|tối)\s+(?:nay|mai)|"
    r"(?:(?:hạn|vào|đến|trước|buổi|sáng|chiều|tối)\s+)+(?:thứ\s+(?:hai|ba|tư|năm|sáu|bảy|[2-7])|"
    r"chủ nhật)(?:\s+tuần sau)?|"
    r"(?:thứ\s+(?:hai|ba|tư|năm|sáu|bảy)|chủ nhật)\s+tuần sau|"
    r"ưu tiên\s+(?:cao nhất|thấp nhất|cao|thấp|trung bình))\s*$",
    re.IGNORECASE,
)
_TEXT_FIELD = {"create_task": "title", "create_reminder": "message", "search_tasks": "query"}
_MULTI = re.compile(
    r"\b(?:và|rồi|sau đó|hôm nay|ngày mai|ngày kia|tuần sau|ưu tiên)\b", re.IGNORECASE
)
_TIMEISH = re.compile(r"\d|\b(?:ngay|gio|tuan|thang|toi|sang|chieu|mai|nay)\b")


def _plain(text: str) -> str:
    text = unicodedata.normalize("NFKD", text.casefold()).replace("đ", "d")
    return " ".join("".join(ch for ch in text if not unicodedata.combining(ch)).split())


def literal_content(message: str) -> str:
    """Content between the command prefix and trailing time/priority phrases, or ''."""
    text = " ".join(message.strip().rstrip(".!?").split())
    prefix = _PREFIX.match(text)
    if not prefix:
        return ""
    rest = text[prefix.end() :]
    for _ in range(3):  # strip up to a few trailing time/priority phrases
        stripped = _SUFFIX.sub("", rest)
        if stripped == rest:
            break
        rest = stripped
    content = rest.strip()
    if not content or len(content) > 150 or re.search(r"[^\w\s]", content, re.UNICODE):
        return ""
    if _MULTI.search(content):
        return ""
    return content


def repair_tool_args(
    tool_name: str, args: dict[str, Any], message: str, now: datetime
) -> dict[str, Any]:
    """Return a repaired copy of `args`; the input is not modified."""
    fixed = dict(args)

    field = _TEXT_FIELD.get(tool_name)
    if field and isinstance(fixed.get(field), str):
        content = literal_content(message)
        # Only fix text the user never wrote; a shorter span of their own words is kept.
        if content and _plain(fixed[field]) not in _plain(message):
            fixed[field] = content

    if tool_name in ("create_task", "create_reminder"):
        resolved = resolve_time(message, now)
        if resolved is not None:
            time_field, when = resolved
            expected_field = "deadline" if tool_name == "create_task" else "remindAt"
            if time_field == expected_field:
                fixed[time_field] = when.isoformat()

    if tool_name == "create_task":
        priority = resolve_priority(message)
        if priority is not None:
            fixed["priority"] = priority
            # A bare priority phrase gives no date: drop a guessed deadline.
            if resolve_time(message, now) is None and not _TIMEISH.search(
                _plain(_SUFFIX.sub("", message))
            ):
                fixed.pop("deadline", None)

    # Only on creation: on updates a null or empty value may mean "clear this field".
    if tool_name in ("create_task", "create_reminder"):
        for key in [k for k, v in fixed.items() if v is None or v == ""]:
            fixed.pop(key)
    if tool_name == "create_task":
        # A free-text description the user never wrote is invented by the model.
        desc = fixed.get("description")
        if isinstance(desc, str) and _plain(desc) not in _plain(message):
            fixed.pop("description")
    return fixed
