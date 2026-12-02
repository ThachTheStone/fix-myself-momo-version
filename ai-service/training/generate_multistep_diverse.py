"""Generate dependent search-and-act examples with held-out topics and IDs."""

from __future__ import annotations

import json
import random
from datetime import datetime, timedelta
from pathlib import Path

from training.generate_data import normalize

ROOT = Path(__file__).resolve().parent
TRAIN_TOPICS = [
    "kiểm tra tủ đông",
    "soạn biên bản",
    "gửi bảng kê",
    "xếp tài liệu",
    "kiểm tra máy in",
    "đặt lịch khám",
    "gọi nhà cung cấp",
    "sửa khóa cửa",
    "dọn bàn làm việc",
    "mua giấy in",
    "chuẩn bị bài giảng",
    "kiểm kê phụ kiện",
]
TEST_TOPICS = ["in nhãn kho", "đọc bản thiết kế", "kiểm tra màn cửa", "gửi bản dự toán"]


def make_split(topics: list[str], days: list[str], prefix: str, training: bool) -> list[dict]:
    rows = []
    for day in days:
        now = datetime.fromisoformat(f"{day}T08:00:00+07:00")
        tomorrow = (now + timedelta(days=1)).replace(hour=16).isoformat()
        for index, topic in enumerate(topics):
            task = f"{prefix}-TASK-{index:03d}"
            fixture = {"tasks": [{"id": task, "title": topic, "status": "todo"}]}
            forms = [
                ("đánh dấu hoàn thành", "complete_task", {"taskId": task}),
                ("đổi ưu tiên sang mức 1", "set_priority", {"taskId": task, "priority": 1}),
                (
                    "dời hạn sang 16h chiều mai",
                    "update_task",
                    {"taskId": task, "deadline": tomorrow},
                ),
                (
                    "đặt nhắc nhở lúc 16h chiều mai",
                    "create_reminder",
                    {"taskId": task, "message": topic, "remindAt": tomorrow},
                ),
            ]
            for instruction, tool, args in forms:
                message = f"Tìm task {topic}, nếu chỉ có một kết quả thì {instruction}."
                first = {"tool": "search_tasks", "args": {"query": topic}}
                second = {"tool": tool, "args": args}
                if training:
                    rows.append(
                        {
                            "now": now.isoformat(),
                            "message": message,
                            "expect": [first],
                            "group": "multi_step_train",
                        }
                    )
                    rows.append(
                        {
                            "now": now.isoformat(),
                            "message": message,
                            "expect": [second],
                            "group": "multi_step_train",
                            "messages": [
                                {"role": "user", "content": message},
                                {
                                    "role": "assistant",
                                    "content": None,
                                    "tool_calls": [
                                        {
                                            "id": "call_search",
                                            "type": "function",
                                            "function": {
                                                "name": "search_tasks",
                                                "arguments": {"query": topic},
                                            },
                                        }
                                    ],
                                },
                                {
                                    "role": "tool",
                                    "tool_call_id": "call_search",
                                    "name": "search_tasks",
                                    "content": json.dumps(
                                        {"data": fixture["tasks"]}, ensure_ascii=False
                                    ),
                                },
                            ],
                        }
                    )
                else:
                    rows.append(
                        {
                            "now": now.isoformat(),
                            "message": message,
                            "expect": [first, second],
                            "group": "multi_step",
                            "tool_results": [fixture],
                        }
                    )
    random.Random(550 if training else 551).shuffle(rows)
    for index, row in enumerate(rows, 1):
        row["id"] = f"{prefix.lower()}_diverse_{index:05d}"
    return rows


def main() -> None:
    train = make_split(TRAIN_TOPICS, ["2035-02-09", "2035-07-11"], "MTRAIN", True)
    test = make_split(TEST_TOPICS, ["2036-04-15"], "MTEST", False)
    paths = [
        p
        for p in ROOT.glob("*.jsonl")
        if p.name not in {"train-multistep-diverse.jsonl", "multistep-new-test.jsonl"}
    ]
    paths += [ROOT.parent / "eval/cases.jsonl", ROOT.parent / "eval/holdout.jsonl"]
    previous = [
        json.loads(line)
        for path in paths
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    old_text = {normalize(row["message"]) for row in previous}
    train_text = {normalize(row["message"]) for row in train}
    test_text = {normalize(row["message"]) for row in test}
    if train_text & (test_text | old_text) or test_text & old_text:
        raise ValueError("Multi-step messages overlap existing datasets")
    old_dates = {row["now"][:10] for row in previous}
    if ({row["now"][:10] for row in train} | {row["now"][:10] for row in test}) & old_dates:
        raise ValueError("Multi-step dates overlap existing datasets")
    for name, rows in (
        ("train-multistep-diverse.jsonl", train),
        ("multistep-new-test.jsonl", test),
    ):
        (ROOT / name).write_text(
            "".join(json.dumps(row, ensure_ascii=False) + "\n" for row in rows), encoding="utf-8"
        )
        print(name, len(rows))


if __name__ == "__main__":
    main()
