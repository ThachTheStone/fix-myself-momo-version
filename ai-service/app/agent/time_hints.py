"""Experimental high-confidence Vietnamese date hints for evaluation."""

from __future__ import annotations

import re
import unicodedata
from datetime import datetime, timedelta

from app.agent.prompt import VN_TZ


def _plain(text: str) -> str:
    text = unicodedata.normalize("NFKD", text.casefold()).replace("đ", "d")
    return " ".join("".join(ch for ch in text if not unicodedata.combining(ch)).split())


def time_hint(message: str, now: datetime) -> str:
    """Return a hint only for a single explicit, unambiguous trailing time phrase."""
    text = _plain(message).strip(" .!?")
    now = now.astimezone(VN_TZ) if now.tzinfo else now.replace(tzinfo=VN_TZ)
    phrases = {
        "sang nay": (0, 9, 0),
        "chieu nay": (0, 15, 0),
        "toi nay": (0, 20, 0),
        "sang mai": (1, 9, 0),
        "chieu mai": (1, 15, 0),
        "toi mai": (1, 20, 0),
        "hom nay": (0, None, None),
        "ngay mai": (1, None, None),
        "thu hai tuan sau": (7 - now.weekday(), None, None),
    }
    matches = [
        phrase for phrase in phrases if re.search(r"(?<!\w)" + re.escape(phrase) + r"$", text)
    ]
    if len(matches) != 1:
        return ""
    phrase = matches[0]
    if phrase == "ngay mai" and re.search(
        r"(?:^|\s)(?:sang|chieu|toi|buoi)\s*$", text[: -len(phrase)]
    ):
        return ""
    # More than one temporal phrase could indicate a range or an ambiguous title.
    if any(
        re.search(r"(?<!\w)" + re.escape(other) + r"(?!\w)", text[: -len(phrase)])
        for other in phrases
    ):
        return ""
    is_reminder = text.startswith(("nhac toi ", "nhac minh ", "dat loi nhac "))
    is_task = text.startswith(
        ("them viec ", "tao viec ", "them task ", "tao task ", "luu cong viec ")
    )
    if not (is_reminder or is_task):
        return ""
    days, hour, minute = phrases[phrase]
    if hour is None:
        hour, minute = (8, 0) if is_reminder else (23, 59)
    resolved = (now + timedelta(days=days)).replace(
        hour=hour, minute=minute, second=0, microsecond=0
    )
    if resolved < now:
        return ""
    field = "remindAt" if is_reminder else "deadline"
    return f"Gợi ý thời gian theo câu người dùng: {field}={resolved.isoformat()}."


def priority_hint(message: str) -> str:
    text = _plain(message).strip(" .!?")
    if not text.startswith(
        ("them viec ", "tao viec ", "them task ", "tao task ", "luu cong viec ")
    ):
        return ""
    options = (("uu tien cao nhat", 1), ("uu tien thap nhat", 4))
    if (
        sum(
            bool(re.search(r"(?<!\w)" + re.escape(suffix) + r"(?!\w)", text))
            for suffix, _ in options
        )
        > 1
    ):
        return ""
    for suffix, value in options:
        if re.search(r"(?<!\w)" + re.escape(suffix) + r"$", text):
            return (
                f"Gợi ý theo câu người dùng: priority={value}; cụm chỉ ưu tiên "
                "không thuộc tên task."
            )
    return ""
