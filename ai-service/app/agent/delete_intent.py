"""Recognize a plain "delete this one task" command.

Used only as a fallback when the small model answers such a command without calling any
tool (it then claims the task does not exist without having searched). Deliberately
narrow: anything about several tasks, reminders or a vague reference is left to the model.
"""

from __future__ import annotations

import re
import unicodedata

_COMMAND = re.compile(
    r"^(?:hãy\s+)?(?:xóa|xoá)(?:\s+(?:giúp|hộ|cho)\s+(?:mình|tôi))?\s+"
    r"(?P<noun>(?:công việc|việc|task)\s+)?(?P<name>.+?)"
    r"(?P<list>\s+khỏi danh sách(?: việc)?)?"
    r"(?:\s+(?:đi|nhé|(?:giúp|hộ)\s+(?:mình|tôi)))*$",
    re.IGNORECASE,
)
_UNSUPPORTED = re.compile(
    r"^(?:lời nhắc|nhắc nhở|đã|hôm|ngày|đầu|cuối|vừa|mới|quá hạn|trong|của|có|nào|đó|này|kia|nó)\b"
    r"|\b(?:tất cả|toàn bộ|hết|các|những|mọi|và|rồi|sau đó)\b"
    r"|\b(?:đó|này|kia|nó|vừa rồi)$",
    re.IGNORECASE,
)


def delete_target(message: str) -> str:
    """Return the task name of a simple single-task delete command, or ''."""
    text = " ".join(unicodedata.normalize("NFC", message).split()).rstrip(" .!?")
    match = _COMMAND.match(text)
    if not match or not (match["noun"] or match["list"]):
        return ""
    name = match["name"].strip()
    if not name or len(name) > 150 or re.search(r"[,;:.!?]", name) or _UNSUPPORTED.search(name):
        return ""
    return name
