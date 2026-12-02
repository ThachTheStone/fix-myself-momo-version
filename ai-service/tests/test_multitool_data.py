from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path

from app.tools.server_tools import build_p0_registry
from training.generate_data import normalize
from training.generate_multitool import FINAL_TOPICS, TEST_TOPICS, TRAIN_TOPICS, make_split

ROOT = Path(__file__).resolve().parents[1]


def read(path: str) -> list[dict]:
    return [json.loads(line) for line in (ROOT / path).read_text(encoding="utf-8").splitlines()]


def test_multitool_data_is_reproducible_valid_and_separate():
    train = read("training/train-multitool.jsonl")
    test = read("training/multitool-test.jsonl")
    final = read("training/multitool-final.jsonl")
    assert train == make_split("TR", TRAIN_TOPICS, 120, "2027-06-02")
    assert test == make_split("QA", TEST_TOPICS, 8, "2029-08-14")
    assert final == make_split("FINAL", FINAL_TOPICS, 8, "2031-05-02")
    prior_paths = (
        "training/train.jsonl",
        "training/train-augmented.jsonl",
        "training/train-time-varied.jsonl",
        "training/new-test.jsonl",
        "training/fresh-test.jsonl",
        "training/time-test.jsonl",
        "training/final-independent.jsonl",
        "eval/cases.jsonl",
        "eval/holdout.jsonl",
    )
    prior = [row for path in prior_paths for row in read(path)]

    def messages(rows):
        return {normalize(row["message"]) for row in rows}

    assert messages(train).isdisjoint(messages(test) | messages(final) | messages(prior))
    assert messages(test).isdisjoint(messages(final) | messages(prior))
    assert messages(final).isdisjoint(messages(prior))
    assert {row["now"][:10] for row in train}.isdisjoint(row["now"][:10] for row in prior)
    assert {row["now"][:10] for row in test}.isdisjoint(row["now"][:10] for row in prior + train)
    assert {row["now"][:10] for row in final}.isdisjoint(
        row["now"][:10] for row in prior + train + test
    )
    registry = build_p0_registry()
    for row in train + test + final:
        if not row["expect"]:
            if row in train:
                assert row["answer"].strip()
            continue
        for step in row["expect"]:
            tool = registry.get(step["tool"])
            assert tool is not None
            tool.args_model.model_validate(
                step["args"], context={"now": datetime.fromisoformat(row["now"])}
            )
    assert any(row.get("messages") for row in train)
    assert any(row["group"] == "multi_step" and row.get("tool_results") for row in test)
