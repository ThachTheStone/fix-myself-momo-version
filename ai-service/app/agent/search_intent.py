"""Recognize a plain "find this task" command.

Used only to stop the small model from creating a task or reminder when the user asked to
search. Deliberately narrow: compound, conditional, plural or vague requests are left to
the model.
"""

from __future__ import annotations

import re
import unicodedata

_COMMAND = re.compile(
    r"^(?:hãy\s+)?(?:tìm kiếm|tìm)(?:\s+(?:giúp|hộ|cho)\s+(?:mình|tôi))?\s+"
    r"(?:công việc|việc|task)\s+(?P<name>.+?)"
    r"(?:\s+(?:với|đi|nhé|(?:giúp|hộ)\s+(?:mình|tôi)))*$",
    re.IGNORECASE,
)
_UNSUPPORTED = re.compile(
    r"^(?:đã|hôm|ngày|đầu|cuối|vừa|mới|quá hạn|trong|của|có|nào|đó|này|kia|nó)\b"
    r"|\b(?:tất cả|toàn bộ|các|những|mọi|và|rồi|sau đó|nếu)\b"
    r"|\b(?:đó|này|kia|nó|vừa rồi)$",
    re.IGNORECASE,
)


def search_target(message: str) -> str:
    """Return the task name of a simple search command, or ''."""
    text = " ".join(unicodedata.normalize("NFC", message).split()).rstrip(" .!?")
    match = _COMMAND.match(text)
    if not match:
        return ""
    name = match["name"].strip()
    if not name or len(name) > 150 or re.search(r"[,;:.!?]", name) or _UNSUPPORTED.search(name):
        return ""
    return name
