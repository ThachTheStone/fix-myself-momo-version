"""Validate tokenization of calls, clarification text and tool-result continuations."""

import json
import os
from pathlib import Path

os.environ.setdefault("HF_HOME", str(Path(__file__).resolve().parent / ".cache"))

from transformers import AutoTokenizer  # noqa: E402

from training.train_lora import MODEL, encode_case  # noqa: E402


def main() -> None:
    root = Path(__file__).resolve().parent
    rows = [
        json.loads(line)
        for line in (root / "train-multitool.jsonl").read_text(encoding="utf-8").splitlines()
    ]
    tools = json.loads((root / "tool-schema.json").read_text(encoding="utf-8"))
    tokenizer = AutoTokenizer.from_pretrained(MODEL, local_files_only=True)
    selected = [
        next(row for row in rows if not row["expect"]),
        next(row for row in rows if row.get("messages")),
        next(row for row in rows if row["group"] == "batch"),
    ]
    for row in selected:
        encoded = encode_case(tokenizer, tools, row, 4096, full_tools=True)
        assert any(label != -100 for label in encoded["labels"])
        print(row["group"], len(encoded["input_ids"]), "tokens")
    maximum = 0
    for row in rows:
        encoded = encode_case(tokenizer, tools, row, 4096, full_tools=True)
        maximum = max(maximum, len(encoded["input_ids"]))
    print("Validated", len(rows), "training examples; max tokens", maximum)
    clarification_path = root / "train-clarification.jsonl"
    if clarification_path.exists():
        clarification = [
            json.loads(line) for line in clarification_path.read_text(encoding="utf-8").splitlines()
        ]
        for row in clarification:
            encode_case(tokenizer, tools, row, 4096, full_tools=True)
        print("Validated", len(clarification), "additional clarification examples")
    multistep_path = root / "train-multistep-diverse.jsonl"
    if multistep_path.exists():
        followups = [
            row
            for line in multistep_path.read_text(encoding="utf-8").splitlines()
            if (row := json.loads(line)).get("messages")
        ]
        for row in followups:
            encoded = encode_case(tokenizer, tools, row, 4096, full_tools=True)
            if row["message"] not in tokenizer.decode(encoded["input_ids"][-256:]):
                raise ValueError(f"User request outside 256-token trainable suffix: {row['id']}")
        print("Validated", len(followups), "followups with user context inside 256-token suffix")


if __name__ == "__main__":
    main()
