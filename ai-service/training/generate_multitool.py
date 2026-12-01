"""Synthetic tool diversity and clarification data with separate held-out IDs/topics."""

from __future__ import annotations

import json
import random
from pathlib import Path

from training.generate_data import normalize

ROOT = Path(__file__).resolve().parent
TRAIN_TOPICS = ["lập ngân sách", "kiểm tra tủ lạnh", "soạn bài thuyết trình", "đối chiếu biên lai"]
TEST_TOPICS = ["kiểm tra dụng cụ", "soạn thư giới thiệu", "dọn kệ bếp", "in hợp đồng thuê"]
FINAL_TOPICS = ["thay pin đồng hồ", "chốt lịch triển lãm", "rà lại thực đơn", "in nhãn hành lý"]
NO_TOOL_TRAIN = [
    ("Đánh dấu hoàn thành giúp mình.", "Bạn muốn đánh dấu hoàn thành task nào?"),
    ("Xóa công việc đó đi.", "Bạn cho mình biết task nào cần xóa nhé?"),
    ("Đổi ưu tiên của việc này.", "Bạn cho mình mã task và mức ưu tiên cần đặt nhé?"),
    ("Tạo việc mới giúp tôi, chưa có tên.", "Bạn muốn đặt tên công việc là gì?"),
    ("Đặt nhắc nhở nhưng tôi chưa biết lúc nào.", "Bạn muốn nhắc vào thời gian nào và về việc gì?"),
]
NO_TOOL_TEST = [
    "Hoàn thành cho tôi nhé.",
    "Bỏ giúp mình công việc này.",
    "Đặt lại mức ưu tiên đi.",
    "Tạo task giúp mình, tên chưa nghĩ ra.",
    "Nhắc mình nhé, chưa chọn thời điểm.",
]
NO_TOOL_FINAL = [
    "Đánh dấu một việc xong giúp mình.",
    "Xóa giúp một task nhé.",
    "Đổi mức ưu tiên hộ tôi.",
    "Thêm việc mới nhưng chưa có tên.",
    "Tạo lời nhắc nhưng chưa xác định giờ.",
]


def make_split(prefix: str, topics: list[str], count: int, day: str) -> list[dict]:
    rows: list[dict] = []
    now = f"{day}T08:00:00+07:00"

    def add(message: str, tool: str, args: dict, group: str) -> None:
        rows.append(
            {
                "now": now,
                "message": message,
                "expect": [{"tool": tool, "args": args}],
                "group": group,
            }
        )

    for index in range(count):
        task = f"{prefix}-{index:03d}"
        other = f"{prefix}-{index + 200:03d}"
        topic = topics[index % len(topics)]
        priority = index % 4 + 1
        second_priority = (index + 2) % 4 + 1
        add(f"Xem chi tiết task mã {task}", "get_task", {"taskId": task}, "lookup")
        add(
            f"Đặt ưu tiên task mã {task} thành {priority}",
            "set_priority",
            {"taskId": task, "priority": priority},
            "priority",
        )
        add(f"Đánh dấu task mã {task} đã hoàn thành", "complete_task", {"taskId": task}, "complete")
        add(f"Xóa task mã {task}", "delete_task", {"taskId": task}, "delete")
        add(
            f"Đổi tên task mã {task} thành {topic}",
            "update_task",
            {"taskId": task, "title": topic},
            "update",
        )
        add(
            f"Đổi ưu tiên hàng loạt: {task} mức {priority}, {other} mức {second_priority}",
            "reprioritize_tasks",
            {
                "items": [
                    {"taskId": task, "priority": priority},
                    {"taskId": other, "priority": second_priority},
                ]
            },
            "batch",
        )
        if index % 4 == 0:
            add(f"Tìm công việc {topic}", "search_tasks", {"query": topic}, "search")
    no_tool = (
        NO_TOOL_TRAIN
        if prefix == "TR"
        else [(text, None) for text in (NO_TOOL_TEST if prefix == "QA" else NO_TOOL_FINAL)]
    )
    for _ in range(20 if prefix == "TR" else 1):
        for message, answer in no_tool:
            row = {"now": now, "message": message, "expect": [], "group": "refuse_or_ask"}
            if answer is not None:
                row["answer"] = answer
            rows.append(row)
    multi_topics = topics * (4 if prefix == "TR" else 1)
    for index, topic in enumerate(multi_topics):
        task = f"{prefix}-MULTI-{index}"
        message = f"Tìm task {topic}, nếu chỉ có một kết quả thì đánh dấu hoàn thành."
        first = {"tool": "search_tasks", "args": {"query": topic}}
        second = {"tool": "complete_task", "args": {"taskId": task}}
        fixture = {"tasks": [{"id": task, "title": topic, "status": "todo"}]}
        if prefix != "TR":
            rows.append(
                {
                    "now": now,
                    "message": message,
                    "expect": [first, second],
                    "group": "multi_step",
                    "tool_results": [fixture],
                }
            )
            continue
        rows.append(
            {"now": now, "message": message, "expect": [first], "group": "multi_step_train"}
        )
        rows.append(
            {
                "now": now,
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
                                "function": {"name": "search_tasks", "arguments": {"query": topic}},
                            }
                        ],
                    },
                    {
                        "role": "tool",
                        "tool_call_id": "call_search",
                        "name": "search_tasks",
                        "content": json.dumps({"data": fixture["tasks"]}, ensure_ascii=False),
                    },
                ],
            }
        )
    for _ in range(20 if prefix == "TR" else 1):
        rows.append(
            {
                "now": now,
                "message": (
                    "Liệt kê task trạng thái todo"
                    if prefix == "TR"
                    else "Cho xem task đang ở trạng thái todo"
                    if prefix == "QA"
                    else "Liệt kê các task có trạng thái todo"
                ),
                "expect": [{"tool": "list_tasks", "args": {"status": "todo"}}],
                "group": "list",
            }
        )
    random.Random(74 if prefix == "TR" else 75).shuffle(rows)
    for index, row in enumerate(rows, 1):
        row["id"] = f"{prefix.lower()}_multi_{index:04d}"
    return rows


def main() -> None:
    train = make_split("TR", TRAIN_TOPICS, 120, "2027-06-02")
    test = make_split("QA", TEST_TOPICS, 8, "2029-08-14")
    final = make_split("FINAL", FINAL_TOPICS, 8, "2031-05-02")
    existing = []
    for path in (
        ROOT / "train.jsonl",
        ROOT / "train-augmented.jsonl",
        ROOT / "train-time-varied.jsonl",
        ROOT / "new-test.jsonl",
        ROOT / "fresh-test.jsonl",
        ROOT / "time-test.jsonl",
        ROOT / "final-independent.jsonl",
        ROOT.parent / "eval/cases.jsonl",
        ROOT.parent / "eval/holdout.jsonl",
    ):
        existing.extend(
            json.loads(line)
            for line in path.read_text(encoding="utf-8").splitlines()
            if line.strip()
        )
    train_messages = {normalize(row["message"]) for row in train}
    test_messages = {normalize(row["message"]) for row in test}
    final_messages = {normalize(row["message"]) for row in final}
    existing_messages = {normalize(row["message"]) for row in existing}
    if (
        train_messages & (test_messages | final_messages | existing_messages)
        or test_messages & (final_messages | existing_messages)
        or final_messages & existing_messages
    ):
        raise ValueError("Multi-tool training or test messages overlap another split")
    dates = [{row["now"][:10] for row in split} for split in (train, test, final)]
    existing_dates = {row["now"][:10] for row in existing}
    if any(days & existing_dates for days in dates) or any(
        dates[left] & dates[right] for left, right in ((0, 1), (0, 2), (1, 2))
    ):
        raise ValueError("Multi-tool reference dates overlap another split")
    for name, rows in (
        ("train-multitool.jsonl", train),
        ("multitool-test.jsonl", test),
        ("multitool-final.jsonl", final),
    ):
        (ROOT / name).write_text(
            "".join(json.dumps(row, ensure_ascii=False) + "\n" for row in rows), encoding="utf-8"
        )
        print(name, len(rows), "examples")


if __name__ == "__main__":
    main()
