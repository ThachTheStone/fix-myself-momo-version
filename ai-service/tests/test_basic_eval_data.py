import json
from pathlib import Path

from app.tools.schemas import ListTasksArgs


def test_basic_assistant_cases_distinguish_chat_from_data_queries():
    path = Path(__file__).resolve().parents[1] / "eval" / "user-assistant-basics.jsonl"
    rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
    assert len({row["id"] for row in rows}) == len(rows) == 7
    chat = [row for row in rows if row["group"] == "chat"]
    summaries = [row for row in rows if row["group"] == "multi_step"]
    assert len(chat) == 5 and all(not row["expect"] for row in chat)
    assert len(summaries) == 2
    for row in summaries:
        assert row["expect"][0]["tool"] == "list_tasks"
        ListTasksArgs.model_validate(row["expect"][0]["args"])
        assert row["tool_results"][0]["tasks"]
        assert row["responseMustContain"]
