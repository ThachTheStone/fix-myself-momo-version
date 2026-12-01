"""Generate varied training and held-out task-estimate and priority examples."""

from __future__ import annotations

import json
import random
from pathlib import Path

ROOT = Path(__file__).resolve().parent
TRAIN_ACTIONS = [
    "dọn ngăn kéo",
    "nộp báo cáo quý",
    "sửa máy in",
    "xếp tài liệu",
    "xem bản vẽ",
    "gọi nhà cung cấp",
    "chuẩn bị bài giảng",
    "kiểm tra vườn",
    "đọc hồ sơ",
    "tập piano",
    "rua chen",
    "kiem tra may bom",
    "viet bao cao",
    "sap xep tai lieu",
]
TEST_ACTIONS = ["lắp giá sách", "phân loại chứng từ", "xem lịch bảo trì", "kiem tra loa"]


def make_rows(actions: list[str], days: list[str], prefix: str) -> list[dict]:
    rows = []
    for day in days:
        for action in actions:
            specs = []
            for minutes in (15, 30, 45, 60, 90):
                specs.extend(
                    [
                        (
                            f"Thêm việc {action}, ước lượng {minutes} phút",
                            {"title": action, "estimateMin": minutes},
                            "estimate",
                        ),
                        (
                            f"Tạo task {action} mất khoảng {minutes} phút",
                            {"title": action, "estimateMin": minutes},
                            "estimate",
                        ),
                    ]
                )
            for priority in range(1, 5):
                specs.append(
                    (
                        f"Tạo việc {action} ưu tiên {priority}",
                        {"title": action, "priority": priority},
                        "priority",
                    )
                )
            specs.extend(
                [
                    (f"Việc gấp: {action}", {"title": action, "priority": 1}, "priority"),
                    (
                        f"Thêm task {action} ưu tiên cao",
                        {"title": action, "priority": 1},
                        "priority",
                    ),
                    (
                        f"Thêm task {action} ưu tiên thấp",
                        {"title": action, "priority": 4},
                        "priority",
                    ),
                    (f"them task {action}", {"title": action}, "create"),
                ]
            )
            for message, args, group in specs:
                rows.append(
                    {
                        "now": f"{day}T08:00:00+07:00",
                        "message": message,
                        "expect": [{"tool": "create_task", "args": args}],
                        "group": group,
                    }
                )
    random.Random(761 if prefix == "regtrain" else 762).shuffle(rows)
    for index, row in enumerate(rows, 1):
        row["id"] = f"{prefix}_{index:05d}"
    return rows


def main() -> None:
    for filename, rows in (
        (
            "train-regression.jsonl",
            make_rows(TRAIN_ACTIONS, ["2027-09-03", "2027-11-05"], "regtrain"),
        ),
        ("regression-new-test.jsonl", make_rows(TEST_ACTIONS, ["2032-04-11"], "regtest")),
    ):
        (ROOT / filename).write_text(
            "".join(json.dumps(row, ensure_ascii=False) + "\n" for row in rows), encoding="utf-8"
        )
        print(filename, len(rows))


if __name__ == "__main__":
    main()
