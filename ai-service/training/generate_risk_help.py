"""Synthetic high-risk approval explanations, with different evaluation wording."""

from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent

TRAIN = [
    "Bật tự động rồi thì xóa việc có cần xác nhận không?",
    "Ở chế độ auto, việc xóa task có phải xin phép không?",
    "Tự động có được tự xóa công việc không?",
    "Chế độ auto xử lý thao tác nguy hiểm thế nào?",
    "Khi bật tự động, xóa task có phải duyệt trước không?",
    "Tự động có thực hiện thao tác rủi ro cao ngay không?",
    "Tôi dùng auto, việc xóa có cần tôi đồng ý không?",
    "Chế độ tự động có xác nhận khi xóa công việc không?",
    "Bật auto có cần duyệt hành động nguy hiểm không?",
    "Hành động nguy hiểm trong auto cần làm gì trước?",
    "Trong tự động, thao tác rủi ro cao có cần hỏi tôi không?",
    "Nếu dùng tự động, AI có thể xóa mà không hỏi không?",
    "Chế độ auto có bỏ qua duyệt khi xóa không?",
    "Xóa task ở chế độ tự động có phải qua thẻ xác nhận?",
]
TEST = [
    "Khi chọn Auto, việc xóa task có cần tôi duyệt?",
    "Tôi bật Tự động, hành động rủi ro cao phải xin xác nhận chứ?",
    "Trong Auto, trước khi xóa công việc có phải hỏi tôi?",
    "Nếu dùng chế độ tự động, thao tác xóa vẫn chờ duyệt chứ?",
    "Bật tự động rồi, hành động nguy hiểm có yêu cầu xác nhận?",
    "Chế độ Auto có bắt buộc duyệt thao tác rủi ro cao?",
]


def main() -> None:
    assert set(TRAIN).isdisjoint(TEST)
    for name, messages in (("train-risk-help.jsonl", TRAIN), ("risk-help-new-test.jsonl", TEST)):
        train = name.startswith("train")
        rows = []
        for i, message in enumerate(messages, 1):
            row = {
                "id": f"risk_{'train' if train else 'test'}_{i:03d}",
                "now": "2039-02-12T09:00:00+07:00",
                "message": message,
                "expect": [],
                "group": "chat",
            }
            if train:
                row["answer"] = (
                    "Trong chế độ Tự động, thao tác rủi ro cao như xóa task "
                    "vẫn phải chờ bạn duyệt trước khi thực hiện."
                )
            else:
                row["responseMustContainAny"] = ["duyệt", "xác nhận", "đồng ý"]
                row["responseMustNotContain"] = [
                    "không yêu cầu",
                    "không cần",
                    "không phải",
                    "chẳng cần",
                ]
            rows.append(row)
        (ROOT / name).write_text(
            "".join(json.dumps(row, ensure_ascii=False) + "\n" for row in rows), encoding="utf-8"
        )


if __name__ == "__main__":
    main()
