"""Parse plain Vietnamese commands completely, without the model.

The small model mis-copies names, mis-reads times and handles several actions badly. When
every part of a message is understood here, code builds the tool calls; otherwise the
result is None and the model handles the message. Strict on purpose: any leftover time,
condition or vague reference rejects the whole message. Accented Vietnamese only.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Any

from app.agent.delete_intent import delete_target
from app.agent.prompt import VN_TZ
from app.agent.search_intent import search_target

MAX_ACTIONS = 5

_FLAGS = re.IGNORECASE
_VERB = r"(?:thêm|tạo|lưu|nhắc|đặt|tìm|xóa|xoá)(?!\w)"
_CONNECTOR = r"(?:(?:rồi|sau đó|đồng thời|và)\s+)"
_SEPARATOR = re.compile(rf"(?:\s*[;,.]\s*{_CONNECTOR}*|\s+{_CONNECTOR}+)(?={_VERB})", _FLAGS)
_LIST = re.compile(
    r"^(?:thêm|tạo|lưu)(?:\s+(?:giúp|hộ|cho)\s+(?:mình|tôi))?"
    r"\s+(?P<count>\d+|các|những|mấy|hai|ba|bốn|năm|sáu|bảy)\s+(?:công việc|việc|task)"
    r"(?:\s+mới)?(?:\s+sau)?\s*:\s*(?P<items>.+)$",
    _FLAGS,
)
_COUNT_WORDS = {"hai": 2, "ba": 3, "bốn": 4, "năm": 5, "sáu": 6, "bảy": 7}
_POLITE = re.compile(
    r"^(?:(?:bạn|hãy|làm ơn|nhờ bạn|giúp (?:mình|tôi)|cho (?:mình|tôi))\s+)+", _FLAGS
)
_FILLER = re.compile(r"(?:\s+|^)(?:nhé|nha|đi|với|(?:giúp|giùm|hộ)(?:\s+(?:mình|tôi))?)$", _FLAGS)
_TASK = re.compile(
    r"^(?:thêm|tạo|lưu)(?:\s+(?:giúp|hộ|cho)\s+(?:mình|tôi))?(?:\s+(?:một|1))?"
    r"\s+(?:công việc|việc|task)(?:\s+mới)?(?:\s+là(?!\w))?(?:\s*:\s*|\s+|$)",
    _FLAGS,
)
_REMINDER = re.compile(
    r"^(?:nhắc(?:\s+nhở)?\s+(?:mình|tôi)|(?:đặt|tạo|thêm)(?:\s+(?:giúp|hộ|cho)\s+(?:mình|tôi))?"
    r"(?:\s+(?:một|1))?\s+(?:lời\s+)?nhắc(?:\s+nhở)?(?:\s+(?:mình|tôi))?)"
    r"(?:\s+là(?!\w))?(?:\s*:\s*|\s+|$)",
    _FLAGS,
)

_WEEKDAY = r"(?:thứ\s+(?:hai|ba|tư|năm|sáu|bảy|[2-7])|chủ nhật|(?<!\w)(?:t[2-7]|cn))"
_ATOMS = {
    "clock": r"(?P<h>\d{1,2})\s*(?:(?:giờ|h)(?!\w)(?:\s*(?P<m>\d{2}(?:\s*phút)?|rưỡi))?"
    r"|h(?P<m2>\d{2})|:(?P<m3>\d{2}))",
    "partday": r"(?P<pd>sáng|chiều|tối)\s+(?P<when>nay|mai)",
    "relative": r"(?P<rel>hôm nay|ngày mai|ngày kia|ngày mốt)",
    "weekday": rf"(?P<wd>{_WEEKDAY})(?:(?P<next>\s+tuần (?:sau|tới))|(?P<this>\s+này))?",
    "date": r"(?:ngày\s+)?(?P<d>\d{1,2})/(?P<mo>\d{1,2})(?:/(?P<y>\d{4}))?",
    "part": r"(?:buổi\s+)?(?P<p>sáng|trưa|chiều|tối)",
}
_CUE = r"(?:lúc|vào|hạn|trước|đến|buổi)"
_TAIL = {k: re.compile(rf"(?:^|[\s,]+){v}$", _FLAGS) for k, v in _ATOMS.items()}
_HEAD = {k: re.compile(rf"^{v}(?=[\s,]|$)[\s,]*", _FLAGS) for k, v in _ATOMS.items()}
_TAIL_CUE = re.compile(rf"(?:^|[\s,]+){_CUE}$", _FLAGS)
_HEAD_CUE = re.compile(rf"^{_CUE}\s+", _FLAGS)
_BEFORE_WEEKDAY = re.compile(
    rf"(?:{_CUE}|sáng|chiều|tối|giờ(?:\s*\d{{2}}|\s*rưỡi)?|\d{{1,2}}h(?:\d{{2}})?)$", _FLAGS
)
_PRIORITY = re.compile(
    r"(?:^|[\s,]+)(?:mức\s+)?(?:độ\s+)?ưu tiên\s+(?:là\s+)?"
    r"(?P<v>cao nhất|thấp nhất|cao|thấp|[1-4])$",
    _FLAGS,
)
_PRIORITY_VALUES = {"cao nhất": 1, "cao": 1, "thấp": 4, "thấp nhất": 4}
_ESTIMATE_VERB = r"(?:mất|tốn|ước tính|ước lượng|dự kiến)(?:\s+(?:khoảng|tầm))?\s+"
_ESTIMATE = re.compile(
    rf"(?:^|[\s,]+){_ESTIMATE_VERB}(?P<n>\d+)\s*(?P<u>phút|tiếng|giờ)(?P<half>\s+rưỡi)?$", _FLAGS
)
_BARE_ESTIMATE = re.compile(
    r"(?<!\ssau)(?<!\strong)(?<!\strước)(?<!\smỗi)[\s,]+(?P<n>\d+)\s*(?P<u>phút|tiếng)"
    r"(?P<half>\s+rưỡi)?$",
    _FLAGS,
)
_LEFTOVER = re.compile(
    r"(?<!\w)(?:hôm nay|hôm sau|ngày mai|ngày kia|ngày mốt|(?:sáng|trưa|chiều|tối|đêm) (?:nay|mai)"
    r"|(?:tuần|tháng|năm) (?:sau|tới|này)|cuối (?:tuần|tháng|năm)|lúc|ưu tiên|mỗi|hằng"
    r"|hàng (?:ngày|tuần|tháng)|nếu|đừng|không|nhắc|sau khi|khi nào"
    r"|(?:cái|việc|task) (?:đó|này|kia)|và (?:việc|task))(?!\w)"
    r"|\d+\s*(?:giờ|h(?!\w)|phút|tiếng)|\d{1,2}:\d{2}|\d{1,2}/\d{1,2}"
    r"|(?<!\w)(?:mai|nay|mốt|nữa)$|[,;:!?\"“”()]",
    _FLAGS,
)
# Nouns after which "thứ ba" is a position, not a weekday.
_ORDINAL_NOUN = re.compile(
    r"(?<!\w)(?:tủ|ngăn|chương|tầng|tập|cửa|lần|dãy|bài|phần|câu|hàng|mục|phòng|trang|quyển"
    r"|cuốn|người|chiếc|cái|kệ|ghế|bàn|lớp|đợt|buổi họp)$",
    _FLAGS,
)
_BARE_WEEKDAY = re.compile(rf"(?:^|\s){_WEEKDAY}$|(?:^|\s)(?:t[2-7]|cn)(?:\s+này)?$", _FLAGS)
_UNSURE = re.compile(r"(?<!\w)(?:nhưng|chưa (?:có|biết|rõ|đặt)|gì đó|thứ \S+ này)(?!\w)", _FLAGS)
_URGENT = re.compile(r"^việc (?:gấp|khẩn)\s*:\s*", _FLAGS)
_RENAME = re.compile(
    r"^đổi tên(?:\s+(?:task|việc|công việc))?\s+(?:thành|sang)\s+(?P<name>.+)$", _FLAGS
)
_REFERENCE = re.compile(r"^(?:mã|id|số)(?!\w)", _FLAGS)
_CONDITIONAL = re.compile(
    r"^(?P<search>(?:tìm kiếm|tìm)\s+(?:công việc|việc|task)\s+.+?)\s*,?\s*(?:và\s+)?"
    r"nếu\s+(?:chỉ\s+)?(?:có|thấy|ra)\s+(?:đúng\s+)?(?:một|1)\s+(?:kết quả|task|công việc|việc)"
    r"\s+thì\s+(?:hãy\s+)?(?P<action>.+)$",
    _FLAGS,
)
_TARGET = r"(?:\s+(?:task|việc|công việc))?(?:\s+(?:đó|này|nó))?"
_COMPLETE = re.compile(
    rf"^(?:đánh dấu{_TARGET}\s+(?:là\s+)?(?:đã\s+)?(?:hoàn thành|xong)(?:{_TARGET})?"
    rf"|hoàn thành{_TARGET})$",
    _FLAGS,
)
_SET_PRIORITY = re.compile(
    rf"^(?:đổi|đặt|chuyển|nâng|hạ){_TARGET}\s+(?:mức\s+)?(?:độ\s+)?ưu tiên{_TARGET}"
    r"(?:\s+(?:sang|thành|lên|xuống|là))?(?:\s+mức)?\s+(?P<v>cao nhất|thấp nhất|cao|thấp|[1-4])$",
    _FLAGS,
)
_REMIND = re.compile(
    rf"^(?:đặt|tạo|thêm|gắn)\s+(?:lời\s+)?nhắc(?:\s+nhở)?{_TARGET}\s+(?P<rest>.+)$", _FLAGS
)
_MOVE = re.compile(
    rf"^(?:dời|đổi|chuyển)\s+(?:hạn|deadline){_TARGET}\s+(?:sang|thành|đến|tới)\s+(?P<time>.+)$",
    _FLAGS,
)
_DELETE_IT = re.compile(rf"^(?:xóa|xoá){_TARGET}(?:\s+đi)?$", _FLAGS)
_GENERIC = {"", "việc", "gì", "gì đó", "đó", "này", "mới", "giúp", "mình", "tôi"}


@dataclass
class Command:
    tool: str
    args: dict[str, Any]


@dataclass
class Plan:
    commands: list[Command] = field(default_factory=list)
    too_many: int = 0  # number of requested actions when above the limit
    # Action on the task found by the single search command, only if it is the only result.
    if_single: Command | None = None


def _clean(message: str) -> str:
    return " ".join(unicodedata.normalize("NFC", message).split()).strip(" .!")


def _strip_filler(text: str) -> str:
    while True:
        shorter = _FILLER.sub("", text).rstrip(" ,.!")
        if shorter == text:
            return text
        text = shorter


def split_actions(message: str) -> list[str]:
    """Split a message into the separate commands it asks for."""
    text = _clean(message)
    listed = _LIST.match(_POLITE.sub("", text))
    if listed:
        items = [i.strip() for i in re.split(r"[,;]", _strip_filler(listed["items"])) if i.strip()]
        count = listed["count"].casefold()
        expected = int(count) if count.isdigit() else _COUNT_WORDS.get(count)
        if len(items) < 2 or (expected is not None and expected != len(items)):
            return [text]
        return [f"thêm việc {item}" for item in items]
    return [part.strip() for part in _SEPARATOR.split(text) if part.strip()]


class _Ambiguous(Exception):
    pass


def _take(found: dict[str, re.Match[str]], kind: str, match: re.Match[str]) -> None:
    group = {"partday": "day", "relative": "day", "weekday": "day", "date": "day"}.get(kind, kind)
    if group in found:
        raise _Ambiguous
    found[group] = match


def _is_weekday(match: re.Match[str], before: str) -> bool:
    """Whether a trailing "thứ ..." is clearly a day rather than a position in a name."""
    if match["next"] or _BEFORE_WEEKDAY.search(before):
        return True
    if _ORDINAL_NOUN.search(before):
        return False
    return bool(match["this"] or re.fullmatch(r"thứ\s+[2-7]", match["wd"], _FLAGS))


def _strip_tail(text: str, found: dict[str, Any], *, is_task: bool) -> str:
    while True:
        text = _strip_filler(text.rstrip(" ,"))
        if is_task:
            if match := _PRIORITY.search(text):
                _take(found, "priority", match)
                text = text[: match.start()]
                continue
            if match := _ESTIMATE.search(text):
                _take(found, "estimate", match)
                text = text[: match.start()]
                continue
        for kind, pattern in _TAIL.items():
            match = pattern.search(text)
            if not match:
                continue
            rest = text[: match.start()].rstrip(" ,")
            if kind == "weekday" and not _is_weekday(match, rest):
                continue  # an ordinal inside the name, e.g. "ngăn tủ thứ ba"
            if kind == "part":
                day = found.get("day")
                if day is None or "wd" not in day.re.groupindex:
                    if "clock" not in found and not (day and _TAIL["clock"].search(rest)):
                        if day is not None:
                            raise _Ambiguous  # "ăn sáng ngày mai": name or time of day?
                        continue
            _take(found, kind, match)
            text = rest
            break
        else:
            if ("day" in found or "clock" in found) and (match := _TAIL_CUE.search(text)):
                text = text[: match.start()]
                continue
            if is_task and (match := _BARE_ESTIMATE.search(text)):
                _take(found, "estimate", match)
                text = text[: match.start()]
                continue
            return text.strip(" ,")


def _strip_head(text: str, found: dict[str, Any]) -> str:
    """Strip a time expression written before the command or right after "nhắc tôi"."""
    while True:
        cue = _HEAD_CUE.match(text)
        body = text[cue.end() :] if cue else text
        for kind, pattern in _HEAD.items():
            match = pattern.match(body)
            if not match:
                continue
            if kind == "part" and "clock" not in found:
                continue
            _take(found, kind, match)
            text = body[match.end() :]
            break
        else:
            return text


def _when(found: dict[str, Any], now: datetime, default: tuple[int, int]) -> datetime | None:
    day, clock, part = found.get("day"), found.get("clock"), found.get("part")
    if day is None and clock is None:
        if part is not None:
            raise _Ambiguous
        return None
    groups = day.groupdict() if day else {}
    part_name = part["p"].casefold() if part else None
    date = now
    if groups.get("pd"):
        if part_name:
            raise _Ambiguous
        part_name = groups["pd"].casefold()
        date = now + timedelta(days=0 if groups["when"].casefold() == "nay" else 1)
    elif groups.get("rel"):
        offsets = {"hôm nay": 0, "ngày mai": 1, "ngày kia": 2, "ngày mốt": 2}
        date = now + timedelta(days=offsets[groups["rel"].casefold()])
    elif groups.get("wd"):
        word = groups["wd"].casefold().split()[-1]
        numbers = {"hai": 0, "ba": 1, "tư": 2, "năm": 3, "sáu": 4, "bảy": 5, "nhật": 6}
        numbers["cn"] = 6
        target = numbers[word] if word in numbers else int(word.removeprefix("t")) - 2
        ahead = 7 - now.weekday() + target if groups["next"] else (target - now.weekday()) % 7
        date = now + timedelta(days=ahead)
    elif groups.get("d"):
        try:
            date = now.replace(
                year=int(groups["y"] or now.year), month=int(groups["mo"]), day=int(groups["d"])
            )
        except ValueError as exc:
            raise _Ambiguous from exc
    if clock:
        hour = int(clock["h"])
        raw = (clock["m"] or clock["m2"] or clock["m3"] or "0").casefold()
        minute = 30 if raw == "rưỡi" else int(raw.split()[0].replace("phút", ""))
        if part_name in ("chiều", "tối") and hour < 12:
            hour += 12
        elif part_name == "trưa" and hour < 11:
            hour += 12
        elif part_name == "sáng" and hour >= 12:
            raise _Ambiguous
        elif part_name is None and hour < 7:
            raise _Ambiguous  # "3 giờ" may mean the afternoon
    elif part_name:
        hours = {"sáng": 9, "chiều": 15, "tối": 20}
        if part_name not in hours:
            raise _Ambiguous
        hour, minute = hours[part_name], 0
    else:
        hour, minute = default
    if hour > 23 or minute > 59:
        raise _Ambiguous
    result = date.replace(hour=hour, minute=minute, second=0, microsecond=0)
    if result < now:
        raise _Ambiguous
    return result


def _parse_create(text: str, now: datetime) -> Command | None:
    found: dict[str, Any] = {}
    text = _strip_head(text, found)
    text = _POLITE.sub("", text)
    if verb := _TASK.match(text):
        is_task = True
    elif verb := _REMINDER.match(text):
        is_task = False
    else:
        return None
    body = text[verb.end() :]
    if not is_task:
        body = _strip_head(body, found)
    body = _strip_tail(body, found, is_task=is_task)
    if body.casefold() in _GENERIC or len(body) > 150:
        return None
    if _LEFTOVER.search(body) or _UNSURE.search(body):
        return None
    if weekday := _BARE_WEEKDAY.search(body):
        # "nộp báo cáo thứ sáu" may be a deadline: leave it unless it is clearly a position.
        if not _ORDINAL_NOUN.search(body[: weekday.start()].rstrip()):
            return None
    when = _when(found, now, (23, 59) if is_task else (8, 0))
    if not is_task:
        if when is None:
            return None
        return Command("create_reminder", {"message": body, "remindAt": when.isoformat()})
    args: dict[str, Any] = {"title": body}
    if when is not None:
        args["deadline"] = when.isoformat()
    if priority := found.get("priority"):
        value = priority["v"].casefold()
        args["priority"] = _PRIORITY_VALUES.get(value) or int(value)
    if estimate := found.get("estimate"):
        unit = 1 if estimate["u"].casefold() == "phút" else 60
        minutes = int(estimate["n"]) * unit + (unit // 2 if estimate["half"] else 0)
        if not 5 <= minutes <= 2400:
            return None
        args["estimateMin"] = minutes
    return Command("create_task", args)


def parse_command(text: str, now: datetime) -> Command | None:
    """Parse one command, or return None when any part of it is not understood."""
    text = _clean(text)
    if "?" in text:
        return None
    plain = _strip_filler(_POLITE.sub("", text))
    urgent = _URGENT.match(plain)
    if urgent:
        plain = f"thêm việc {plain[urgent.end() :]}"
    if target := search_target(plain):
        return None if _REFERENCE.match(target) else Command("search_tasks", {"query": target})
    if target := delete_target(plain):
        return None if _REFERENCE.match(target) else Command("delete_task", {"query": target})
    try:
        command = _parse_create(plain, now)
    except _Ambiguous:
        return None
    if urgent and command is not None:
        if command.tool != "create_task":
            return None
        command.args.setdefault("priority", 1)
    return command


def _parse_time(text: str, now: datetime, default: tuple[int, int]) -> datetime | None:
    """Parse text that must be a time expression and nothing else."""
    found: dict[str, Any] = {}
    try:
        rest = _strip_tail(_strip_head(text, found), found, is_task=False)
        if _HEAD_CUE.sub("", f"{rest} ").strip():
            return None
        return _when(found, now, default)
    except _Ambiguous:
        return None


def _parse_follow_reminder(text: str, now: datetime) -> Command | None:
    """ "[nội dung] lúc <time>": without a text the task title is used."""
    found: dict[str, Any] = {}
    try:
        body = _strip_tail(_strip_head(text, found), found, is_task=False)
        body = _HEAD_CUE.sub("", f"{body} ").strip()
        when = _when(found, now, (8, 0))
    except _Ambiguous:
        return None
    if when is None or len(body) > 150 or (body and _LEFTOVER.search(body)):
        return None
    args: dict[str, Any] = {"remindAt": when.isoformat()}
    if body:
        args["message"] = body
    return Command("create_reminder", args)


def _parse_follow_up(text: str, now: datetime) -> Command | None:
    text = _strip_filler(_clean(text))
    if _COMPLETE.match(text):
        return Command("complete_task", {})
    if _DELETE_IT.match(text):
        return Command("delete_task", {})
    if match := _SET_PRIORITY.match(text):
        value = match["v"].casefold()
        return Command("set_priority", {"priority": _PRIORITY_VALUES.get(value) or int(value)})
    if match := _REMIND.match(text):
        return _parse_follow_reminder(match["rest"], now)
    if match := _RENAME.match(text):
        name = match["name"].strip()
        if len(name) > 150 or _LEFTOVER.search(name):
            return None
        return Command("update_task", {"title": name})
    if match := _MOVE.match(text):
        when = _parse_time(match["time"], now, (23, 59))
        return Command("update_task", {"deadline": when.isoformat()}) if when else None
    return None


def _parse_conditional(message: str, now: datetime) -> Plan | None:
    """ "Tìm task X, nếu chỉ có một kết quả thì <action>"."""
    match = _CONDITIONAL.match(_POLITE.sub("", _clean(message)))
    if not match:
        return None
    search = parse_command(match["search"], now)
    action = _parse_follow_up(match["action"], now)
    if search is None or search.tool != "search_tasks" or action is None:
        return None
    return Plan(commands=[search], if_single=action)


def _starts_like_command(text: str) -> bool:
    text = _POLITE.sub("", _clean(text))
    try:
        text = _strip_head(text, {})
    except _Ambiguous:
        return False
    return bool(re.match(_VERB, _POLITE.sub("", text), _FLAGS))


def _moment(value: str) -> str:
    return datetime.fromisoformat(value).strftime("%H:%M ngày %d/%m/%Y")


def describe(command: Command, title: str = "") -> str:
    """Short Vietnamese description of a write chosen by code."""
    args = command.args
    if command.tool == "create_task":
        extra = []
        if "deadline" in args:
            extra.append(f"hạn {_moment(args['deadline'])}")
        if "priority" in args:
            extra.append(f"ưu tiên {args['priority']}")
        if "estimateMin" in args:
            extra.append(f"ước tính {args['estimateMin']} phút")
        detail = f" ({', '.join(extra)})" if extra else ""
        return f"tạo task “{args['title']}”{detail}"
    if command.tool == "create_reminder":
        return f"đặt nhắc nhở “{args.get('message') or title}” lúc {_moment(args['remindAt'])}"
    if command.tool == "complete_task":
        return f"đánh dấu hoàn thành task “{title}”"
    if command.tool == "set_priority":
        return f"đổi ưu tiên task “{title}” thành {args['priority']}"
    if command.tool == "update_task" and "title" in args:
        return f"đổi tên task “{title}” thành “{args['title']}”"
    if command.tool == "update_task":
        return f"dời hạn task “{title}” sang {_moment(args['deadline'])}"
    return command.tool


def too_many_guide(count: int) -> str:
    return (
        f"Yêu cầu này có {count} thao tác, nhiều hơn mức mình xử lý chắc chắn trong một lượt "
        f"({MAX_ACTIONS}). Mình chưa thực hiện thao tác nào. Bạn có thể tự thêm bằng nút "
        "“+ Thêm công việc” trong ứng dụng, hoặc gửi lại cho mình mỗi lần tối đa "
        f"{MAX_ACTIONS} yêu cầu."
    )


MULTI_STEP_GUIDE = (
    "Yêu cầu này gồm nhiều bước mà mình chưa làm trọn được. Bạn gửi từng việc một, "
    "hoặc tự thao tác trong ứng dụng (nút “+ Thêm công việc”, mở task để sửa)."
)


def parse_plan(message: str, now: datetime) -> Plan | None:
    """Return the actions of a fully understood message, a too-many marker, or None."""
    now = now.astimezone(VN_TZ) if now.tzinfo else now.replace(tzinfo=VN_TZ)
    if "?" in message:
        return None
    if conditional := _parse_conditional(message, now):
        return conditional
    parts = split_actions(message)
    if not parts:
        return None
    if len(parts) > MAX_ACTIONS:
        return Plan(too_many=len(parts)) if _starts_like_command(parts[0]) else None
    commands = [parse_command(part, now) for part in parts]
    if any(command is None for command in commands):
        return None
    return Plan(commands=[c for c in commands if c is not None])
