"""Check streaming LoRA merge against a direct tensor calculation."""

from __future__ import annotations

import json
import tempfile
from pathlib import Path

import torch
from merge_lora import merge
from safetensors.torch import load_file, save_file


def main() -> None:
    run_dir = Path(__file__).resolve().parent / "runs"
    run_dir.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=run_dir) as tmp:
        root = Path(tmp)
        base, adapter, out = root / "base", root / "adapter", root / "out"
        base.mkdir()
        adapter.mkdir()
        weight = torch.arange(12, dtype=torch.float16).reshape(3, 4)
        other = torch.tensor([7, 8], dtype=torch.int32)
        a = torch.tensor([[1, 2, 3, 4]], dtype=torch.float32)
        b = torch.tensor([[1], [2], [3]], dtype=torch.float32)
        save_file({"model.block.weight": weight, "other": other}, base / "model.safetensors")
        save_file(
            {
                "base_model.model.model.block.lora_A.weight": a,
                "base_model.model.model.block.lora_B.weight": b,
            },
            adapter / "adapter_model.safetensors",
        )
        (adapter / "adapter_config.json").write_text(
            json.dumps({"peft_type": "LORA", "r": 1, "lora_alpha": 2, "bias": "none"}),
            encoding="utf-8",
        )
        assert merge(adapter, base, out) == 1
        result = load_file(out / "model.safetensors")
        assert torch.equal(result["model.block.weight"], (weight.float() + b @ a * 2).half())
        assert torch.equal(result["other"], other)
        try:
            merge(adapter, base, out)
        except ValueError:
            pass
        else:
            raise AssertionError("Must not overwrite an existing output model")
    print("LoRA merge matches direct calculation; unchanged tensor preserved.")


if __name__ == "__main__":
    main()
