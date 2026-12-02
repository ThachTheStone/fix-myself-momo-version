"""Create synthetic focus examples with separate wording for evaluation."""

from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent

TRAIN = [
    ("Cho mình tập trung 15 phút", 15),
    ("Bắt đầu phiên focus 30 phút", 30),
    ("Tôi muốn một phiên tập trung kéo dài 40 phút", 40),
    ("Khởi động chế độ tập trung trong 20 phút", 20),
    ("Mở một phiên focus dài 50 phút", 50),
    ("Hãy bắt đầu tập trung 10 phút", 10),
    ("Giúp tôi tập trung trong 60 phút", 60),
    ("Bật phiên tập trung 35 phút", 35),
]
TRAIN_ASK = [
    "Tôi muốn tập trung nhưng chưa quyết định bao lâu.",
    "Mở một phiên focus, chưa chọn thời lượng.",
    "Khởi động tập trung giúp tôi, để sau tính số phút.",
    "Bắt đầu focus, tôi chưa có thời gian cụ thể.",
    "Cho tôi phiên tập trung mà chưa nói bao lâu.",
    "Tôi cần tập trung, lát nữa mới chọn thời lượng.",
]
TEST = [
    ("Tạo phiên tập trung trong 55 phút", 55),
    ("Bật focus giúp mình 12 phút", 12),
    ("Tập trung trong 80 phút nhé", 80),
]
TEST_ASK = [
    "Bắt đầu focus giúp, tôi chưa chọn số phút.",
    "Tạo một phiên tập trung nhưng không rõ thời lượng.",
    "Tôi muốn tập trung, chưa biết là bao lâu.",
]


def make_rows(pairs: list[tuple[str, int]], questions: list[str], prefix: str) -> list[dict]:
    rows = []
    for message, duration in pairs:
        rows.append(
            {
                "message": message,
                "expect": [{"tool": "start_focus_session", "args": {"durationMin": duration}}],
                "group": "focus",
            }
        )
    for message in questions:
        row = {"message": message, "expect": [], "group": "refuse_or_ask"}
        if prefix == "focus_train":
            row["answer"] = "Bạn muốn tập trung trong bao nhiêu phút?"
        rows.append(row)
    for i, row in enumerate(rows, 1):
        row.update(id=f"{prefix}_{i:03d}", now="2032-03-01T08:00:00+07:00")
    return rows


def main() -> None:
    train = make_rows(TRAIN, TRAIN_ASK, "focus_train")
    test = make_rows(TEST, TEST_ASK, "focus_test")
    assert {r["message"] for r in train}.isdisjoint(r["message"] for r in test)
    for name, rows in (("train-focus.jsonl", train), ("focus-new-test.jsonl", test)):
        (ROOT / name).write_text(
            "".join(json.dumps(row, ensure_ascii=False) + "\n" for row in rows), encoding="utf-8"
        )


if __name__ == "__main__":
    main()
