"""Experimental literal content extraction, only for narrow evaluation examples."""

from __future__ import annotations

import re

_PREFIX = re.compile(
    r"^(?:thêm việc|tạo việc|thêm task|tạo task|lưu công việc|nhắc tôi|nhắc mình|đặt lời nhắc)\s+",
    re.IGNORECASE,
)
_SUFFIX = re.compile(
    r"\s+(?:hôm nay|ngày mai|sáng nay|chiều nay|tối nay|sáng mai|chiều mai|tối mai|"
    r"thứ hai tuần sau|ưu tiên cao nhất|ưu tiên thấp nhất)$",
    re.IGNORECASE,
)


def literal_content_hint(message: str) -> str:
    """Return the exact content only for a simple request with a recognized suffix."""
    text = " ".join(message.strip().rstrip(".!?").split())
    prefix = _PREFIX.match(text)
    suffix = _SUFFIX.search(text)
    if not prefix or not suffix or prefix.end() >= suffix.start():
        return ""
    content = text[prefix.end() : suffix.start()].strip()
    if not content or len(content) > 150 or re.search(r"[^\w\s]", content, re.UNICODE):
        return ""
    # Avoid guessing when the extracted text itself contains time or multiple requests.
    if re.search(r"\b(?:và|rồi|sau đó|hôm nay|ngày mai|tuần sau|ưu tiên)\b", content, re.I):
        return ""
    return content
