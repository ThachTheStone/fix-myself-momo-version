"""Generate approval questions with explicit yes/no polarity and held-out variants."""

from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent
YES = [
    "Ở chế độ auto, xóa một task có cần tôi duyệt không?",
    "Khi tự động được bật, xóa việc có phải xin xác nhận không?",
    "Dùng auto thì thao tác nguy hiểm có cần người dùng đồng ý?",
    "Tự động có cần hỏi trước lúc xóa một việc không?",
    "Tôi chọn auto, việc xóa có phải chờ tôi duyệt không?",
    "Đang bật tự động, hành động rủi ro cao cần xác nhận chứ?",
    "Với auto, xóa task có bắt buộc được duyệt không?",
    "Thao tác xóa trong chế độ tự động phải hỏi người dùng chứ?",
    "Bật auto rồi có cần phê duyệt hành động rủi ro cao không?",
    "Tôi dùng tự động, xóa công việc cần xác nhận trước phải không?",
]
NO = [
    "Auto có được xóa task ngay mà không cần hỏi tôi không?",
    "Tự động có thể bỏ qua phê duyệt khi xóa công việc chứ?",
    "Có thể xóa việc trong auto mà không cần tôi đồng ý không?",
    "Bật tự động thì hành động rủi ro cao được chạy thẳng chứ?",
]
TEST = [
    "Dùng chế độ Auto, trước khi xóa task có cần chờ tôi duyệt?",
    "Ở Tự động, xóa công việc có bắt buộc xác nhận trước không?",
    "Cho hỏi bật Auto thì xóa một việc phải xin phép người dùng chứ?",
    "Tự động có cần tôi đồng ý trước hành động rủi ro cao không?",
    "Chế độ Auto có phải hỏi trước khi xóa một task?",
    "Khi để Tự động, thao tác xóa công việc vẫn cần duyệt phải không?",
]
TEST_NO = [
    "Trong Auto có thể xóa một task mà không hỏi người dùng không?",
    "Khi bật Tự động, có thể bỏ qua xác nhận trước khi xóa việc không?",
    "Chế độ Auto được xóa thẳng công việc không cần duyệt phải không?",
]


def main() -> None:
    assert set(YES + NO).isdisjoint(TEST + TEST_NO)
    groups = [
        ("train-risk-polarity.jsonl", YES + NO),
        ("risk-polarity-new-test.jsonl", TEST + TEST_NO),
    ]
    for name, messages in groups:
        train = name.startswith("train")
        rows = []
        for i, message in enumerate(messages, 1):
            row = {
                "id": f"risk_polarity_{'train' if train else 'test'}_{i:03d}",
                "now": "2040-01-02T08:00:00+07:00",
                "message": message,
                "expect": [],
                "group": "chat",
            }
            if train:
                prefix = "Có." if message in YES else "Không."
                row["answer"] = (
                    f"{prefix} Thao tác rủi ro cao như xóa task luôn cần bạn duyệt "
                    "trước khi thực hiện, kể cả ở chế độ Tự động."
                )
            else:
                row["responseMustContainAny"] = ["duyệt", "xác nhận", "đồng ý", "hỏi"]
                if message in TEST_NO:
                    row["responseMustStartWith"] = "không"
                    row["responseMustNotContain"] = [
                        "không cần duyệt",
                        "không cần xác nhận",
                        "không bắt buộc duyệt",
                        "chưa duyệt",
                        "chưa xác nhận",
                    ]
                else:
                    row["responseMustNotContain"] = [
                        "không",
                        "chẳng",
                        "chưa",
                        "tự động xóa",
                        "tự xóa",
                    ]
            rows.append(row)
        (ROOT / name).write_text(
            "".join(json.dumps(row, ensure_ascii=False) + "\n" for row in rows), encoding="utf-8"
        )


if __name__ == "__main__":
    main()
