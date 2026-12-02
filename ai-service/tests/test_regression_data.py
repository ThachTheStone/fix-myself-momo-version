from __future__ import annotations

import json
from pathlib import Path

from training.generate_data import normalize
from training.generate_regression_data import TEST_ACTIONS, TRAIN_ACTIONS

ROOT = Path(__file__).resolve().parents[1]


def read(path: str) -> list[dict]:
    return [json.loads(line) for line in (ROOT / path).read_text(encoding="utf-8").splitlines()]


def test_new_regression_splits_and_labels() -> None:
    train = read("training/train-regression.jsonl")
    test = read("training/regression-new-test.jsonl")
    prior = [
        row
        for name in (
            "training/train.jsonl",
            "training/train-augmented.jsonl",
            "training/train-time-varied.jsonl",
            "training/train-multitool.jsonl",
            "training/train-clarification.jsonl",
            "training/new-test.jsonl",
            "training/final-test.jsonl",
            "training/fresh-test.jsonl",
            "training/time-test.jsonl",
            "training/final-independent.jsonl",
            "training/multitool-test.jsonl",
            "training/multitool-final.jsonl",
            "training/clarification-test.jsonl",
            "eval/cases.jsonl",
            "eval/holdout.jsonl",
        )
        for row in read(name)
    ]
    prior_text = {normalize(row["message"]) for row in prior}
    train_text = {normalize(row["message"]) for row in train}
    test_text = {normalize(row["message"]) for row in test}
    assert set(TRAIN_ACTIONS).isdisjoint(TEST_ACTIONS)
    assert train_text.isdisjoint(test_text | prior_text) and test_text.isdisjoint(prior_text)
    assert {row["now"][:10] for row in train}.isdisjoint(row["now"][:10] for row in test + prior)
    assert {row["now"][:10] for row in test}.isdisjoint(row["now"][:10] for row in prior)
    assert {row["group"] for row in train} == {"estimate", "priority", "create"}
    assert len({row["id"] for row in train + test}) == len(train) + len(test)
    for row in train + test:
        step = row["expect"][0]
        assert step["tool"] == "create_task"
        assert step["args"]["title"]
        assert "estimateMin" not in step["args"] or 1 <= step["args"]["estimateMin"] <= 1440
        assert "priority" not in step["args"] or 1 <= step["args"]["priority"] <= 4
