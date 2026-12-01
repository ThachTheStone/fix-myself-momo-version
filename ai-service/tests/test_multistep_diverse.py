from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path

from app.tools.schemas import (
    CompleteTaskArgs,
    CreateReminderArgs,
    SearchTasksArgs,
    SetPriorityArgs,
    UpdateTaskArgs,
)
from training.generate_data import normalize
from training.generate_multistep_diverse import TEST_TOPICS, TRAIN_TOPICS

ROOT = Path(__file__).resolve().parents[1]


def read(name: str) -> list[dict]:
    return [
        json.loads(line)
        for line in (ROOT / name).read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]


def test_diverse_multistep_data_is_separate_and_has_valid_followup_arguments():
    train = read("training/train-multistep-diverse.jsonl")
    test = read("training/multistep-new-test.jsonl")
    old = [
        row
        for path in (ROOT / "training").glob("*.jsonl")
        if path.name not in {"train-multistep-diverse.jsonl", "multistep-new-test.jsonl"}
        for row in read(str(path))
    ]
    old += read("eval/cases.jsonl") + read("eval/holdout.jsonl")
    train_text = {normalize(row["message"]) for row in train}
    test_text = {normalize(row["message"]) for row in test}
    old_text = {normalize(row["message"]) for row in old}
    assert set(TRAIN_TOPICS).isdisjoint(TEST_TOPICS)
    assert train_text.isdisjoint(test_text | old_text) and test_text.isdisjoint(old_text)
    assert {r["now"][:10] for r in train}.isdisjoint(r["now"][:10] for r in test + old)
    assert {r["now"][:10] for r in test}.isdisjoint(r["now"][:10] for r in old)
    assert len({r["id"] for r in train + test}) == len(train) + len(test)
    schemas = {
        "search_tasks": SearchTasksArgs,
        "complete_task": CompleteTaskArgs,
        "set_priority": SetPriorityArgs,
        "update_task": UpdateTaskArgs,
        "create_reminder": CreateReminderArgs,
    }
    assert {r["expect"][-1]["tool"] for r in test} == set(schemas) - {"search_tasks"}
    for row in train + test:
        now = datetime.fromisoformat(row["now"])
        for step in row["expect"]:
            schemas[step["tool"]].model_validate(step["args"], context={"now": now})
        if "messages" in row:
            fixture = json.loads(row["messages"][-1]["content"])
            assert len(fixture["tasks"]) == 1
            assert row["expect"][0]["args"]["taskId"] == fixture["tasks"][0]["id"]
        if "tool_results" in row:
            assert row["expect"][1]["args"]["taskId"] == row["tool_results"][0]["tasks"][0]["id"]
