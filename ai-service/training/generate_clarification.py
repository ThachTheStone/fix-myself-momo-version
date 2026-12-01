"""Create paraphrases of requests missing required information, without real user data."""

from __future__ import annotations

import json
import random
from pathlib import Path

from training.generate_data import normalize

ROOT = Path(__file__).resolve().parent
TRAIN = [
    ("Làm xong cái đó giúp mình.", "Bạn muốn hoàn thành công việc nào?"),
    ("Đánh dấu việc kia xong đi.", "Bạn cho mình biết công việc cần hoàn thành nhé?"),
    ("Chuyển một task sang hoàn tất.", "Bạn muốn hoàn thành task nào?"),
    ("Ghi nhận một việc là đã làm xong.", "Bạn cho mình tên hoặc mã công việc cần hoàn thành nhé?"),
    ("Hoàn tất công việc hộ mình.", "Bạn muốn hoàn tất công việc nào?"),
    ("Xóa hộ mình việc kia.", "Bạn muốn xóa công việc nào?"),
    ("Bỏ một task ra khỏi danh sách.", "Bạn cho mình biết task cần xóa nhé?"),
    ("Gỡ công việc vừa nhắc đi.", "Bạn cho mình tên hoặc mã task cần xóa nhé?"),
    ("Cho mình xóa một việc.", "Bạn muốn xóa công việc nào?"),
    ("Bỏ task đó giúp tôi.", "Bạn cho mình biết task cần xóa nhé?"),
    ("Chỉnh mức ưu tiên giúp mình.", "Bạn cho mình mã task và mức ưu tiên cần đặt nhé?"),
    ("Sắp mức ưu tiên cho việc này.", "Bạn muốn đặt mức nào cho task nào?"),
    ("Đổi độ ưu tiên của một task.", "Bạn cho mình biết task và mức ưu tiên nhé?"),
    ("Cập nhật ưu tiên hộ tôi.", "Bạn muốn cập nhật task nào và mức ưu tiên bao nhiêu?"),
    ("Đặt mức quan trọng cho công việc.", "Bạn cho mình biết công việc và mức ưu tiên nhé?"),
    ("Thêm một việc nhưng mình chưa có tên.", "Bạn muốn đặt tên công việc là gì?"),
    ("Tạo giúp mình một công việc, chưa biết tên.", "Bạn muốn đặt tên công việc là gì?"),
    ("Lưu task mới, mình sẽ nghĩ tên sau.", "Bạn muốn đặt tên task là gì?"),
    ("Cho tôi thêm việc mà chưa đặt tiêu đề.", "Bạn cho mình tên công việc nhé?"),
    ("Tạo task mới nhưng bỏ trống tiêu đề.", "Bạn muốn đặt tên task là gì?"),
    ("Nhắc giúp mình một việc, chưa rõ lúc nào.", "Bạn muốn nhắc việc gì và vào lúc nào?"),
    ("Đặt lời nhắc, mình chưa quyết định thời gian.", "Bạn muốn nhắc nội dung gì và khi nào?"),
    ("Tạo nhắc nhở mà chưa có giờ.", "Bạn muốn nhắc việc gì và vào lúc nào?"),
    ("Nhắc mình sau, thời điểm tính tiếp.", "Bạn muốn nhắc việc gì và vào thời điểm nào?"),
    ("Lưu lời nhắc nhưng chưa chọn ngày giờ.", "Bạn muốn nhắc nội dung gì và khi nào?"),
]
TEST = [
    "Giúp tôi hoàn thành một việc chưa nêu tên.",
    "Đánh dấu một task xong hộ tôi.",
    "Xóa một việc mà tôi chưa chỉ rõ.",
    "Gỡ giúp một công việc chưa xác định.",
    "Đặt lại ưu tiên cho một task chưa nêu.",
    "Chỉnh ưu tiên nhưng tôi chưa nói mức.",
    "Thêm task mới, tôi chưa có tiêu đề.",
    "Tạo một việc, để trống tên trước.",
    "Nhắc tôi việc gì đó khi chưa chọn giờ.",
    "Tạo một lời nhắc chưa có thời gian.",
]


def main() -> None:
    paths = [
        ROOT / name
        for name in (
            "train.jsonl",
            "train-augmented.jsonl",
            "train-time-varied.jsonl",
            "train-multitool.jsonl",
            "new-test.jsonl",
            "fresh-test.jsonl",
            "time-test.jsonl",
            "final-independent.jsonl",
            "multitool-test.jsonl",
            "multitool-final.jsonl",
        )
    ] + [ROOT.parent / "eval/cases.jsonl", ROOT.parent / "eval/holdout.jsonl"]
    existing = [
        json.loads(line)
        for path in paths
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    old = {normalize(row["message"]) for row in existing}
    train = [
        {
            "now": "2027-06-03T08:00:00+07:00",
            "message": message,
            "expect": [],
            "group": "refuse_or_ask",
            "answer": answer,
        }
        for message, answer in TRAIN
    ]
    test = [
        {
            "now": "2031-06-03T08:00:00+07:00",
            "message": message,
            "expect": [],
            "group": "refuse_or_ask",
        }
        for message in TEST
    ]
    train_messages = {normalize(row["message"]) for row in train}
    test_messages = {normalize(row["message"]) for row in test}
    if train_messages & (test_messages | old) or test_messages & old:
        raise ValueError("Clarification data overlaps another split")
    existing_days = {row["now"][:10] for row in existing}
    if {row["now"][:10] for row in train + test} & existing_days:
        raise ValueError("Clarification reference dates overlap another split")
    for prefix, rows in (("clarify_train", train), ("clarify_test", test)):
        random.Random(92 if prefix == "clarify_train" else 93).shuffle(rows)
        for index, row in enumerate(rows, 1):
            row["id"] = f"{prefix}_{index:03d}"
        (
            ROOT
            / (
                "train-clarification.jsonl"
                if prefix == "clarify_train"
                else "clarification-test.jsonl"
            )
        ).write_text(
            "".join(json.dumps(row, ensure_ascii=False) + "\n" for row in rows), encoding="utf-8"
        )
        print(prefix, len(rows), "examples")


if __name__ == "__main__":
    main()
