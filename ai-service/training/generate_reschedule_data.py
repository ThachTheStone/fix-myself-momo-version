"""Generate small, separate synthetic sets for rescheduling multiple tasks."""

from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent

TRAIN = [
    ("Dời hạn task a1 và a2 tới 9 giờ sáng mai", "a1", "a2", 9),
    ("Chuyển hạn công việc b3, b4 sang ngày mai lúc 14 giờ", "b3", "b4", 14),
    ("Cập nhật hạn hai task c5 và c6 thành 16 giờ ngày mai", "c5", "c6", 16),
    ("Giúp tôi dời task d7 với d8 tới 10 giờ sáng mai", "d7", "d8", 10),
    ("Lùi deadline hai việc e9 và e10 đến 18 giờ mai", "e9", "e10", 18),
    ("Sắp hạn mới cho f11, f12 vào 8 giờ ngày mai", "f11", "f12", 8),
]
ASK = [
    "Dời hạn nhiều task, chưa chọn ngày mới.",
    "Tôi muốn đổi deadline hàng loạt nhưng chưa xác định task.",
    "Chuyển hạn mấy việc đó, để sau quyết định giờ.",
    "Hãy dời hạn các công việc nhưng tôi chưa nêu công việc nào.",
]
TEST = [
    ("Cho task k31 cùng k32 hạn mới là 11 giờ ngày mai", "k31", "k32", 11),
    ("Lùi hạn cả m41 và m42 tới 15 giờ mai", "m41", "m42", 15),
    ("Đổi deadline p51 với p52 sang 19 giờ ngày mai", "p51", "p52", 19),
]
TEST_ASK = [
    "Dời deadline cho các việc nhưng chưa rõ thời gian.",
    "Đổi hạn hai task mà tôi chưa cung cấp mã.",
    "Sắp xếp lại hạn, tôi chưa biết các việc và ngày giờ.",
]


def make_rows(
    pairs: list[tuple[str, str, str, int]], questions: list[str], prefix: str
) -> list[dict]:
    rows = []
    for message, first, second, hour in pairs:
        deadline = f"2033-01-11T{hour:02d}:00:00+07:00"
        rows.append(
            {
                "message": message,
                "expect": [
                    {
                        "tool": "reschedule_tasks",
                        "args": {
                            "items": [
                                {"taskId": first, "deadline": deadline},
                                {"taskId": second, "deadline": deadline},
                            ]
                        },
                    }
                ],
                "group": "batch",
            }
        )
    for message in questions:
        row = {"message": message, "expect": [], "group": "refuse_or_ask"}
        if prefix == "reschedule_train":
            row["answer"] = "Bạn muốn dời hạn những công việc nào và đến thời gian nào?"
        rows.append(row)
    for i, row in enumerate(rows, 1):
        row.update(id=f"{prefix}_{i:03d}", now="2033-01-10T08:00:00+07:00")
    return rows


def main() -> None:
    train = make_rows(TRAIN, ASK, "reschedule_train")
    test = make_rows(TEST, TEST_ASK, "reschedule_test")
    assert {row["message"] for row in train}.isdisjoint(row["message"] for row in test)
    for name, rows in (("train-reschedule.jsonl", train), ("reschedule-new-test.jsonl", test)):
        (ROOT / name).write_text(
            "".join(json.dumps(row, ensure_ascii=False) + "\n" for row in rows), encoding="utf-8"
        )


if __name__ == "__main__":
    main()
