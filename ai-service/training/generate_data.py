from __future__ import annotations

import json
import random
import unicodedata
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parent
EVAL = ROOT.parent / "eval"
TZ = ZoneInfo("Asia/Ho_Chi_Minh")
TRAIN_ACTIONS = [
    "kiểm tra máy in",
    "gửi báo giá",
    "xếp giấy tờ",
    "mua pin",
    "soạn hợp đồng",
    "rửa xe đạp",
    "thanh toán tiền nước",
    "đọc báo cáo",
    "gọi thợ sửa máy",
    "đăng ký lớp học",
    "đặt lịch nha sĩ",
    "giặt rèm cửa",
    "mua rau",
    "chuẩn bị bữa trưa",
    "kiểm tra email",
    "sắp xếp tủ sách",
    "sửa khóa cửa",
    "tải tài liệu",
    "tập đàn",
    "đi bưu điện",
    "đặt bàn ăn",
    "dọn bàn làm việc",
    "tưới vườn",
    "kiểm tra đơn hàng",
]
TEST_ACTIONS = [
    "nộp tiền thuê nhà",
    "xếp lịch khám mắt",
    "chuẩn bị slide",
    "trả sách thư viện",
    "kiểm tra hóa đơn mạng",
    "đặt mua sơn",
    "đánh bóng giày",
    "chốt danh sách khách",
]
FRESH_ACTIONS = [
    "đổi bóng đèn",
    "soạn thực đơn tuần",
    "kiểm tra lốp xe",
    "gửi thư mời",
    "sơn hàng rào",
    "đăng ký cuộc thi",
]
FRESH_DAYS = ["2028-03-08", "2028-10-21"]
TRAIN_DAYS = ["2026-01-06", "2026-03-11", "2026-06-18", "2026-09-23", "2026-12-03", "2027-02-16"]
TEST_DAYS = ["2027-04-07", "2027-07-09", "2027-10-12"]
TIMES = [
    ("hôm nay", 0, 23, 59),
    ("ngày mai", 1, 23, 59),
    ("sáng nay", 0, 9, 0),
    ("chiều nay", 0, 15, 0),
    ("tối nay", 0, 20, 0),
    ("sáng mai", 1, 9, 0),
    ("chiều mai", 1, 15, 0),
    ("tối mai", 1, 20, 0),
]


def normalize(value: str) -> str:
    return " ".join(unicodedata.normalize("NFKC", value).casefold().split())


def make_rows(actions: list[str], days: list[str], seed: int, prefix: str) -> list[dict]:
    rows = []
    for date in days:
        now = datetime.fromisoformat(date + "T08:00:00").replace(tzinfo=TZ)
        for index, action in enumerate(actions):
            for time_index, (phrase, offset, hour, minute) in enumerate(TIMES):
                target = (now + timedelta(days=offset)).replace(hour=hour, minute=minute)
                if (index + time_index) % 2:
                    if phrase in {"hôm nay", "ngày mai"}:
                        target = target.replace(hour=8, minute=0)
                    lead = (
                        ("Nhắc tôi", "Nhắc mình", "Đặt lời nhắc")[(index + time_index // 2) % 3]
                        if prefix == "train"
                        else "Nhắc tôi"
                    )
                    msg = f"{lead} {action} {phrase}"
                    name = "create_reminder"
                    args = {"message": action, "remindAt": target.isoformat()}
                    group = "reminder"
                else:
                    lead = (
                        ("Thêm việc", "Tạo việc", "Thêm task", "Lưu công việc")[
                            (index // 2 + time_index) % 4
                        ]
                        if prefix == "train"
                        else "Thêm việc"
                    )
                    msg = f"{lead} {action} {phrase}"
                    name = "create_task"
                    args = {"title": action, "deadline": target.isoformat()}
                    group = "datetime"
                rows.append(
                    {
                        "now": now.isoformat(),
                        "message": msg,
                        "expect": [{"tool": name, "args": args}],
                        "group": group,
                    }
                )
            next_monday = (now + timedelta(days=7 - now.weekday())).replace(hour=23, minute=59)
            rows.append(
                {
                    "now": now.isoformat(),
                    "message": f"Tạo việc {action} thứ hai tuần sau",
                    "expect": [
                        {
                            "tool": "create_task",
                            "args": {"title": action, "deadline": next_monday.isoformat()},
                        }
                    ],
                    "group": "datetime",
                }
            )
            rows.extend(
                [
                    {
                        "now": now.isoformat(),
                        "message": f"Tìm việc {action}",
                        "expect": [{"tool": "search_tasks", "args": {"query": action}}],
                        "group": "search_update",
                    },
                    {
                        "now": now.isoformat(),
                        "message": f"Tạo task {action}",
                        "expect": [{"tool": "create_task", "args": {"title": action}}],
                        "group": "create",
                    },
                    {
                        "now": now.isoformat(),
                        "message": f"Thêm task {action} ưu tiên cao nhất",
                        "expect": [
                            {"tool": "create_task", "args": {"title": action, "priority": 1}}
                        ],
                        "group": "priority",
                    },
                    {
                        "now": now.isoformat(),
                        "message": f"Thêm task {action} ưu tiên thấp nhất",
                        "expect": [
                            {"tool": "create_task", "args": {"title": action, "priority": 4}}
                        ],
                        "group": "priority",
                    },
                ]
            )
    if prefix == "train":
        for row in rows[::8]:
            plain = (
                "".join(
                    c
                    for c in unicodedata.normalize("NFD", row["message"])
                    if not unicodedata.combining(c)
                )
                .replace("đ", "d")
                .replace("Đ", "D")
            )
            rows.append({**row, "message": plain})
    random.Random(seed).shuffle(rows)
    for i, row in enumerate(rows, 1):
        row["id"] = f"{prefix}{i:04d}"
    return rows


def make_augmented_rows(excluded_days: set[str]) -> list[dict]:
    """Spread familiar training topics across many new reference dates."""
    start = datetime.fromisoformat("2026-01-01")
    dates = []
    index = 0
    while len(dates) < 48:
        day = (start + timedelta(days=17 * index)).date().isoformat()
        index += 1
        if day not in excluded_days:
            dates.append(day)
    rows = []
    for index, day in enumerate(dates):
        actions = [TRAIN_ACTIONS[(index * 4 + offset) % len(TRAIN_ACTIONS)] for offset in range(4)]
        rows.extend(make_rows(actions, [day], 1000 + index, "train"))
    random.Random(49).shuffle(rows)
    for index, row in enumerate(rows, 1):
        row["id"] = f"aug{index:04d}"
    return rows


def main() -> None:
    old = []
    for filename in ["cases.jsonl", "holdout.jsonl"]:
        old.extend(
            json.loads(line)
            for line in (EVAL / filename).read_text(encoding="utf-8").splitlines()
            if line.strip()
        )
    old_messages = {normalize(row["message"]) for row in old}
    train = make_rows(TRAIN_ACTIONS, TRAIN_DAYS, 42, "train")
    test = make_rows(TEST_ACTIONS, TEST_DAYS, 43, "new")
    fresh = make_rows(FRESH_ACTIONS, FRESH_DAYS, 44, "fresh")
    excluded_days = set(TRAIN_DAYS + TEST_DAYS + FRESH_DAYS)
    excluded_days.update(row["now"][:10] for row in old)
    augmented = make_augmented_rows(excluded_days)
    train_messages = {normalize(row["message"]) for row in train}
    test_messages = {normalize(row["message"]) for row in test}
    fresh_messages = {normalize(row["message"]) for row in fresh}
    augmented_messages = {normalize(row["message"]) for row in augmented}
    if (
        old_messages & (train_messages | test_messages | fresh_messages)
        or train_messages & (test_messages | fresh_messages)
        or augmented_messages & (old_messages | test_messages | fresh_messages)
        or test_messages & fresh_messages
    ):
        raise ValueError("Training/evaluation messages overlap")
    for filename, rows in [
        ("train.jsonl", train),
        ("train-augmented.jsonl", augmented),
        ("new-test.jsonl", test),
        ("dev-20.jsonl", test[:20]),
        ("final-test.jsonl", test[20:]),
        ("fresh-test.jsonl", fresh),
    ]:
        (ROOT / filename).write_text(
            "".join(json.dumps(row, ensure_ascii=False) + "\n" for row in rows), encoding="utf-8"
        )
        print(filename, len(rows), "examples")


if __name__ == "__main__":
    main()
