"""Experimental high-confidence Vietnamese date hints for evaluation."""

from __future__ import annotations

import re
import unicodedata
from datetime import datetime, timedelta

from app.agent.prompt import VN_TZ

# Weekdays are matched on accented text: unaccented "thu sau" could be "thư sau".
_WEEKDAYS = {"hai": 0, "ba": 1, "tư": 2, "năm": 3, "sáu": 4, "bảy": 5}
_WEEKDAYS.update({str(number): number - 2 for number in range(2, 8)})
_TRAILING_WEEKDAY = re.compile(
    r"(?<!\w)(?P<lead>(?:(?:hạn|vào|đến|trước|buổi|sáng|chiều|tối)\s+)*)"
    r"(?:thứ\s+(?P<day>hai|ba|tư|năm|sáu|bảy|[2-7])|(?P<sunday>chủ nhật))"
    r"(?P<next>\s+tuần sau)?$"
)
_PART_OF_DAY = {"sáng": 9, "chiều": 15, "tối": 20}


def _weekday_phrase(message: str, now: datetime) -> tuple[str, tuple[int, int | None, int]] | None:
    """Return (text before the phrase, (days ahead, hour, minute)) for a trailing weekday.

    A cue word or "tuần sau" is required, so ordinals such as "ngăn tủ thứ ba" stay names.
    """
    text = unicodedata.normalize("NFC", " ".join(message.casefold().split())).strip(" .!?")
    match = _TRAILING_WEEKDAY.search(text)
    if not match or not (match["lead"] or match["next"]):
        return None
    target = 6 if match["sunday"] else _WEEKDAYS[match["day"]]
    days = 7 - now.weekday() + target if match["next"] else (target - now.weekday()) % 7
    hours = [hour for word, hour in _PART_OF_DAY.items() if word in match["lead"].split()]
    if len(hours) > 1:
        return None
    return text[: match.start()], (days, hours[0] if hours else None, 0)


def _plain(text: str) -> str:
    text = unicodedata.normalize("NFKD", text.casefold()).replace("đ", "d")
    return " ".join("".join(ch for ch in text if not unicodedata.combining(ch)).split())


def time_hint(message: str, now: datetime) -> str:
    """Return a hint only for a single explicit, unambiguous trailing time phrase."""
    resolved = resolve_time(message, now)
    if resolved is None:
        return ""
    field, when = resolved
    return f"Gợi ý thời gian theo câu người dùng: {field}={when.isoformat()}."


def resolve_time(message: str, now: datetime) -> tuple[str, datetime] | None:
    """Return (field, datetime) for a single explicit, unambiguous trailing time phrase."""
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
        "ngay kia": (2, None, None),
        "thu hai tuan sau": (7 - now.weekday(), None, None),
    }
    # An explicit clock time ("14 gio 30", "14h", "14:30") must not get a default hour.
    if re.search(r"(?<!\w)\d{1,2}\s*(?:gio(?!\w)|h(?![a-z])|:\d{2})", text):
        return None
    weekday = _weekday_phrase(message, now)
    if weekday is not None:
        before, offset = _plain(weekday[0]), weekday[1]
    else:
        matches = [
            phrase for phrase in phrases if re.search(r"(?<!\w)" + re.escape(phrase) + r"$", text)
        ]
        if len(matches) != 1:
            return None
        phrase = matches[0]
        before, offset = text[: -len(phrase)], phrases[phrase]
        if phrase in ("ngay mai", "ngay kia") and re.search(
            r"(?:^|\s)(?:sang|chieu|toi|buoi)\s*$", before
        ):
            return None
    # More than one temporal phrase could indicate a range or an ambiguous title.
    if any(re.search(r"(?<!\w)" + re.escape(other) + r"(?!\w)", before) for other in phrases):
        return None
    is_reminder = text.startswith(("nhac toi ", "nhac minh ", "dat loi nhac "))
    is_task = text.startswith(
        ("them viec ", "tao viec ", "them task ", "tao task ", "luu cong viec ")
    )
    if not (is_reminder or is_task):
        return None
    days, hour, minute = offset
    if hour is None:
        hour, minute = (8, 0) if is_reminder else (23, 59)
    resolved = (now + timedelta(days=days)).replace(
        hour=hour, minute=minute, second=0, microsecond=0
    )
    if resolved < now:
        return None
    field = "remindAt" if is_reminder else "deadline"
    return field, resolved


def resolve_priority(message: str) -> int | None:
    """Return the priority value for a single explicit trailing priority phrase."""
    hint = priority_hint(message)
    if not hint:
        return None
    return 1 if "priority=1" in hint else 4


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
