"""Merge standard PEFT LoRA into original safetensors without loading an entire shard."""

from __future__ import annotations

import argparse
import json
import shutil
import struct
from pathlib import Path

import torch
from safetensors import safe_open


def merge(adapter_dir: Path, base_dir: Path, output_dir: Path) -> int:
    config = json.loads((adapter_dir / "adapter_config.json").read_text(encoding="utf-8"))
    if (
        config.get("peft_type") != "LORA"
        or config.get("fan_in_fan_out")
        or config.get("use_rslora")
        or config.get("rank_pattern")
        or config.get("alpha_pattern")
        or config.get("bias") != "none"
    ):
        raise ValueError("Only standard LoRA with one global rank and alpha is supported.")
    scale = float(config["lora_alpha"]) / int(config["r"])
    if output_dir.exists() and any(output_dir.iterdir()):
        raise ValueError("Output directory must be empty; refusing to overwrite model files.")
    output_dir.mkdir(parents=True, exist_ok=True)
    adapter_path = adapter_dir / "adapter_model.safetensors"
    total = 0
    remaining = set()
    with safe_open(adapter_path, framework="pt", device="cpu") as adapter:
        adapter_keys = set(adapter.keys())
        for key in adapter_keys:
            if not (key.endswith(".lora_A.weight") or key.endswith(".lora_B.weight")):
                raise ValueError(f"Unsupported adapter tensor: {key}")
            if key.endswith(".lora_A.weight"):
                stem = key.removeprefix("base_model.model.").removesuffix(".lora_A.weight")
                if not key.startswith("base_model.model."):
                    raise ValueError("Unexpected adapter tensor prefix")
                if key.replace(".lora_A.weight", ".lora_B.weight") not in adapter_keys:
                    raise ValueError(f"Missing LoRA B matrix for {stem}")
                remaining.add(stem + ".weight")
        if len(adapter_keys) != len(remaining) * 2:
            raise ValueError("Unpaired adapter matrices.")
        shards = sorted(base_dir.glob("model*.safetensors"))
        if not shards:
            raise ValueError("Base model shards not found.")
        for source in shards:
            target = output_dir / source.name
            with source.open("rb") as fin, target.open("wb") as fout:
                header_size = struct.unpack("<Q", fin.read(8))[0]
                header_bytes = fin.read(header_size)
                header = json.loads(header_bytes)
                data_start = 8 + header_size
                fout.write(struct.pack("<Q", header_size))
                fout.write(header_bytes)
                entries = sorted(
                    (
                        (v["data_offsets"][0], v["data_offsets"][1], k)
                        for k, v in header.items()
                        if k != "__metadata__"
                    )
                )
                current = 0
                with safe_open(source, framework="pt", device="cpu") as base:
                    for start, end, name in entries:
                        if start != current or end < start:
                            raise ValueError("Unexpected tensor offsets in base model")
                        fin.seek(data_start + start)
                        if name in remaining:
                            stem = name.removesuffix(".weight")
                            key = "base_model.model." + stem
                            a = adapter.get_tensor(key + ".lora_A.weight").float()
                            b = adapter.get_tensor(key + ".lora_B.weight").float()
                            weight = base.get_tensor(name)
                            if tuple((b @ a).shape) != tuple(weight.shape):
                                raise ValueError(f"LoRA dimensions do not match {name}")
                            merged = (
                                (weight.float() + (b @ a) * scale).to(weight.dtype).contiguous()
                            )
                            raw = merged.view(torch.uint8).numpy().tobytes()
                            if len(raw) != end - start:
                                raise ValueError(f"Unexpected tensor size for {name}")
                            fout.write(raw)
                            remaining.remove(name)
                            total += 1
                        else:
                            left = end - start
                            while left:
                                chunk = fin.read(min(left, 8 * 1024 * 1024))
                                if not chunk:
                                    raise EOFError(f"Truncated model shard {source.name}")
                                fout.write(chunk)
                                left -= len(chunk)
                        current = end
                if fin.seek(0, 2) != data_start + current:
                    raise ValueError("Unexpected bytes at the end of model shard")
        if remaining:
            raise ValueError(f"Adapter targets missing from base: {len(remaining)}")
    for file in base_dir.iterdir():
        if file.is_file() and file.suffix != ".safetensors":
            shutil.copy2(file, output_dir / file.name)
    return total


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--adapter", type=Path, required=True)
    parser.add_argument("--base", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    print(f"merged_tensors={merge(args.adapter, args.base, args.output)}", flush=True)


if __name__ == "__main__":
    main()
