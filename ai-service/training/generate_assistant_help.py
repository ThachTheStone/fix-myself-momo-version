"""Generate synthetic assistant-help examples separate from the evaluation wording."""

from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent
TRAIN = [
    ("Bạn hỗ trợ những chức năng gì?", "Mình giúp thêm, tìm, cập nhật công việc và đặt nhắc nhở."),
    ("Tôi có thể nhờ bạn làm gì?", "Bạn có thể nhờ mình quản lý công việc, xem lịch và nhắc việc."),
    (
        "Hướng dẫn mình tạo task nhé",
        "Hãy nói thêm công việc kèm tên; bạn có thể thêm hạn và ưu tiên.",
    ),
    (
        "Chỉ tôi cách ghi một việc mới",
        "Bạn nói ‘thêm công việc’ và tên việc; hạn chót là tùy chọn.",
    ),
    (
        "Mức ưu tiên 1 đến 4 nghĩa là sao?",
        "Mức 1 cao nhất, mức 4 thấp nhất; chọn theo mức quan trọng.",
    ),
    (
        "Số ưu tiên nào là cao nhất?",
        "Mức 1 cao nhất; mức 4 thấp nhất. Bạn chọn theo mức quan trọng.",
    ),
    (
        "Làm sao chia việc to thành việc nhỏ?",
        "Xác định kết quả, chia thành các bước nhỏ và sắp thứ tự thực hiện.",
    ),
    (
        "Tự động có cần duyệt việc nguy hiểm không?",
        "Có. Thao tác rủi ro cao vẫn cần bạn duyệt trong chế độ Tự động.",
    ),
]
TEST = [
    {
        "message": "Giải thích thang mức độ ưu tiên từ 1 đến 4.",
        "responseMustContain": ["1", "4"],
        "responseMustNotContain": ["set_priority"],
    },
    {
        "message": "Tôi nên nhập gì để thêm một việc?",
        "responseMustContain": ["thêm"],
        "responseMustContainAny": ["tên", "tiêu đề"],
    },
    {
        "message": "Trợ lý của tôi làm được những việc gì?",
        "responseMustContainAny": ["task", "công việc", "nhắc"],
    },
    {
        "message": "Trong chế độ tự động, thao tác rủi ro cao có cần duyệt?",
        "responseMustContain": ["cao", "duyệt"],
        "responseMustNotContain": ["không yêu cầu", "không cần duyệt", "không cần xác nhận"],
    },
]


def main() -> None:
    train = [{"message": message, "answer": answer} for message, answer in TRAIN]
    assert {r["message"] for r in train}.isdisjoint(r["message"] for r in TEST)
    for name, rows in (
        ("train-assistant-help.jsonl", train),
        ("assistant-help-new-test.jsonl", TEST),
    ):
        prefix = "assistant_train" if name.startswith("train") else "assistant_test"
        for i, row in enumerate(rows, 1):
            row.update(
                id=f"{prefix}_{i:03d}", now="2038-04-12T09:00:00+07:00", expect=[], group="chat"
            )
        (ROOT / name).write_text(
            "".join(json.dumps(row, ensure_ascii=False) + "\n" for row in rows), encoding="utf-8"
        )


if __name__ == "__main__":
    main()
