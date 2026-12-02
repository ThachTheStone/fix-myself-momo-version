"""Check compact training arrays preserve the original tokens and masked labels."""

import json
import os
from array import array
from datetime import datetime
from pathlib import Path

os.environ.setdefault("HF_HOME", str(Path(__file__).resolve().parent / ".cache"))

import torch  # noqa: E402
from transformers import AutoTokenizer  # noqa: E402

from app.agent.prompt import build_system_prompt  # noqa: E402
from training.train_lora import MODEL, encode_case  # noqa: E402


def main() -> None:
    root = Path(__file__).resolve().parent
    row = json.loads((root / "train.jsonl").read_text(encoding="utf-8").splitlines()[0])
    tools = json.loads((root / "tool-schema.json").read_text(encoding="utf-8"))
    tokenizer = AutoTokenizer.from_pretrained(MODEL, local_files_only=True)
    encoded = encode_case(tokenizer, tools, row, 4096, full_tools=True)
    messages = [
        {"role": "system", "content": build_system_prompt(datetime.fromisoformat(row["now"]))},
        {"role": "user", "content": row["message"]},
    ]
    prefix = tokenizer.apply_chat_template(
        messages, tools=tools, tokenize=True, add_generation_prompt=True
    )
    ids, labels = encoded["input_ids"], encoded["labels"]
    assert isinstance(ids, array) and isinstance(labels, array)
    assert list(ids[: len(prefix)]) == prefix
    assert list(labels[: len(prefix)]) == [-100] * len(prefix)
    assert list(labels[len(prefix) :]) == list(ids[len(prefix) :])
    assert torch.tensor([ids], dtype=torch.long).tolist()[0] == list(ids)
    print("Compact arrays preserve prompt tokens, answer labels and tensor values.")


if __name__ == "__main__":
    main()
