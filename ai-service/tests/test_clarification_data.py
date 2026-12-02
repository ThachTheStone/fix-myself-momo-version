from __future__ import annotations

import json
from pathlib import Path

from training.generate_data import normalize

ROOT = Path(__file__).resolve().parents[1]


def read(path: str) -> list[dict]:
    return [json.loads(line) for line in (ROOT / path).read_text(encoding="utf-8").splitlines()]


def test_clarification_examples_are_valid_and_disjoint():
    train = read("training/train-clarification.jsonl")
    test = read("training/clarification-test.jsonl")
    prior_paths = (
        "training/train.jsonl",
        "training/train-augmented.jsonl",
        "training/train-time-varied.jsonl",
        "training/train-multitool.jsonl",
        "training/new-test.jsonl",
        "training/fresh-test.jsonl",
        "training/time-test.jsonl",
        "training/final-independent.jsonl",
        "training/multitool-test.jsonl",
        "training/multitool-final.jsonl",
        "eval/cases.jsonl",
        "eval/holdout.jsonl",
    )
    prior = [row for path in prior_paths for row in read(path)]
    train_text = {normalize(row["message"]) for row in train}
    test_text = {normalize(row["message"]) for row in test}
    prior_text = {normalize(row["message"]) for row in prior}
    assert len(train_text) == len(train) and len(test_text) == len(test)
    assert train_text.isdisjoint(test_text | prior_text) and test_text.isdisjoint(prior_text)
    assert {row["now"][:10] for row in train + test}.isdisjoint(row["now"][:10] for row in prior)
    assert {row["now"][:10] for row in train}.isdisjoint(row["now"][:10] for row in test)
    assert all(not row["expect"] and row["answer"].strip() for row in train)
    assert all(not row["expect"] and row["group"] == "refuse_or_ask" for row in test)
