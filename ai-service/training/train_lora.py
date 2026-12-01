from __future__ import annotations

import argparse
import hashlib
import json
import os
import random
import sys
import time
from array import array
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT.parent))
os.environ.setdefault("HF_HOME", str(ROOT / ".cache"))
os.environ.setdefault("PYTORCH_CUDA_ALLOC_CONF", "expandable_segments:True")

import truststore  # noqa: E402

truststore.inject_into_ssl()

import torch  # noqa: E402
from peft import LoraConfig, PeftModel, get_peft_model, prepare_model_for_kbit_training  # noqa: E402
from transformers import AutoModelForCausalLM, AutoTokenizer, BitsAndBytesConfig  # noqa: E402

from app.agent.prompt import build_system_prompt  # noqa: E402
from training.sampling import selected_indices  # noqa: E402

MODEL = "Qwen/Qwen2.5-3B-Instruct"


def read_rows(path: Path) -> list[dict]:
    return [
        json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()
    ]


def encode_case(
    tokenizer, tools: list[dict], row: dict, max_length: int, *, full_tools: bool = False
) -> dict:
    expected = row["expect"]
    step = expected[0] if expected else None
    target = step["tool"] if step else "create_task"
    distractor = "create_task" if target != "create_task" else "create_reminder"
    required = {target, distractor}
    selected_tools = (
        tools if full_tools else [tool for tool in tools if tool["function"]["name"] in required]
    )
    messages = [
        {"role": "system", "content": build_system_prompt(datetime.fromisoformat(row["now"]))},
        *row.get("messages", [{"role": "user", "content": row["message"]}]),
    ]
    if step:
        answer = {
            "role": "assistant",
            "tool_calls": [
                {"type": "function", "function": {"name": step["tool"], "arguments": step["args"]}}
            ],
        }
    else:
        if not isinstance(row.get("answer"), str) or not row["answer"].strip():
            raise ValueError("An example without a tool call must contain a nonempty answer")
        answer = {"role": "assistant", "content": row["answer"]}
    prefix = tokenizer.apply_chat_template(
        messages, tools=selected_tools, tokenize=True, add_generation_prompt=True
    )
    full = tokenizer.apply_chat_template(
        messages + [answer], tools=selected_tools, tokenize=True, add_generation_prompt=False
    )
    if full[: len(prefix)] != prefix:
        raise ValueError(
            "Assistant prompt tokens do not match; refusing to train incorrect labels."
        )
    if len(full) > max_length:
        raise ValueError(
            f"Training sample uses {len(full)} tokens, exceeding max {max_length}; "
            "no truncation applied."
        )
    return {
        "input_ids": array("i", full),
        "labels": array("i", [-100] * len(prefix) + full[len(prefix) :]),
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--max-steps", type=int, default=100)
    parser.add_argument("--save-every", type=int, default=20)
    parser.add_argument("--accumulation", type=int, default=2)
    parser.add_argument("--resume-adapter", type=Path)
    parser.add_argument("--additional-data", type=Path, action="append", default=[])
    parser.add_argument("--start-example", type=int, default=0)
    parser.add_argument("--focus-repeats", type=int, default=1)
    parser.add_argument("--full-tools", action="store_true")
    parser.add_argument("--train-suffix-tokens", type=int, default=256)
    parser.add_argument("--prefix-chunk-tokens", type=int, default=512)
    parser.add_argument("--max-length", type=int, default=4096)
    parser.add_argument("--learning-rate", type=float, default=0.0001)
    parser.add_argument("--memory-fraction", type=float, default=None)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--output", type=Path, default=ROOT / "runs" / "qwen25-3b-v1")
    args = parser.parse_args()
    if (
        args.max_steps < 1
        or args.accumulation < 1
        or args.max_length < 1
        or args.start_example < 0
        or args.focus_repeats < 1
        or args.train_suffix_tokens < 2
        or args.prefix_chunk_tokens < 1
        or (args.memory_fraction is not None and not 0 < args.memory_fraction <= 1)
    ):
        raise ValueError("Training steps, accumulation and sequence length must be positive")
    if not torch.cuda.is_available():
        raise RuntimeError("CUDA GPU is unavailable; no training was started.")
    if args.memory_fraction is not None:
        torch.cuda.set_per_process_memory_fraction(args.memory_fraction, device=0)
    random.seed(args.seed)
    torch.manual_seed(args.seed)
    tools = json.loads((ROOT / "tool-schema.json").read_text(encoding="utf-8"))
    dataset_paths = [ROOT / "train.jsonl", *args.additional_data]
    dataset_hashes = [hashlib.sha256(path.read_bytes()).hexdigest() for path in dataset_paths]
    prompt_path = ROOT.parent / "app" / "agent" / "prompt.py"
    schema_path = ROOT / "tool-schema.json"
    prompt_hash = hashlib.sha256(prompt_path.read_bytes()).hexdigest()
    schema_hash = hashlib.sha256(schema_path.read_bytes()).hexdigest()
    rows = read_rows(dataset_paths[0])
    for dataset in args.additional_data:
        rows.extend(read_rows(dataset))
    tokenizer = AutoTokenizer.from_pretrained(MODEL)
    selected = selected_indices(
        rows, args.focus_repeats, args.seed, args.start_example, args.max_steps * args.accumulation
    )
    examples = {
        index: encode_case(
            tokenizer, tools, rows[index], args.max_length, full_tools=args.full_tools
        )
        for index in sorted(set(selected))
    }
    print(
        "prepared_examples=",
        len(examples),
        "max_tokens=",
        max(len(x["input_ids"]) for x in examples.values()),
        flush=True,
    )
    quant = BitsAndBytesConfig(
        load_in_4bit=True,
        bnb_4bit_quant_type="nf4",
        bnb_4bit_compute_dtype=torch.float16,
        bnb_4bit_use_double_quant=True,
    )
    model = AutoModelForCausalLM.from_pretrained(
        MODEL,
        quantization_config=quant,
        device_map={"": 0},
        torch_dtype=torch.float16,
        low_cpu_mem_usage=True,
    )
    model.config.use_cache = False
    model = prepare_model_for_kbit_training(model, use_gradient_checkpointing=not args.full_tools)
    # PEFT promotes frozen embeddings to fp32; the tied Qwen vocabulary uses
    # hundreds of MB. Keep frozen embeddings in fp16 on small GPUs.
    for module in (model.get_input_embeddings(), model.get_output_embeddings()):
        if (
            module is not None
            and not module.weight.requires_grad
            and module.weight.dtype == torch.float32
        ):
            module.weight.data = module.weight.data.to(torch.float16)
    if args.resume_adapter:
        model = PeftModel.from_pretrained(model, args.resume_adapter, is_trainable=True)
    else:
        model = get_peft_model(
            model,
            LoraConfig(
                r=8,
                lora_alpha=16,
                lora_dropout=0.05,
                target_modules=["q_proj", "v_proj"],
                task_type="CAUSAL_LM",
            ),
        )
    model.print_trainable_parameters()
    model.train()
    optimizer = torch.optim.AdamW(
        (p for p in model.parameters() if p.requires_grad), lr=args.learning_rate
    )
    optimizer.zero_grad(set_to_none=True)
    scaler = torch.amp.GradScaler("cuda")
    start = time.monotonic()
    loss_accum = 0.0
    for step in range(1, args.max_steps + 1):
        for offset in range(args.accumulation):
            index = (step - 1) * args.accumulation + offset
            item = examples[selected[index]]
            ids = torch.tensor([item["input_ids"]], dtype=torch.long, device="cuda:0")
            labels = torch.tensor([item["labels"]], dtype=torch.long, device="cuda:0")
            # Only answer tokens are supervised. Avoid allocating vocabulary logits for
            # thousands of masked prompt tokens, which exceeds a 4 GB GPU.
            answer_tokens = sum(label != -100 for label in item["labels"])
            if not 0 < answer_tokens < len(item["labels"]):
                raise ValueError("The sample must contain both prompt and answer tokens")
            if args.full_tools:
                # Cache the schema without gradients, then leave autocast so it cannot
                # reuse detached LoRA weights during the trainable suffix forward.
                suffix = min(ids.shape[1] - 1, max(args.train_suffix_tokens, answer_tokens + 1))
                prefix_length = ids.shape[1] - suffix
                model.eval()
                past = None
                with torch.no_grad(), torch.autocast(device_type="cuda", dtype=torch.float16):
                    for chunk_start in range(0, prefix_length, args.prefix_chunk_tokens):
                        chunk_end = min(prefix_length, chunk_start + args.prefix_chunk_tokens)
                        past = model(
                            input_ids=ids[:, chunk_start:chunk_end],
                            past_key_values=past,
                            use_cache=True,
                            logits_to_keep=1,
                        ).past_key_values
                model.train()
            with torch.autocast(device_type="cuda", dtype=torch.float16):
                if args.full_tools:
                    logits = model(
                        input_ids=ids[:, prefix_length:],
                        past_key_values=past,
                        use_cache=False,
                        logits_to_keep=answer_tokens + 1,
                    ).logits
                else:
                    logits = model(input_ids=ids, logits_to_keep=answer_tokens + 1).logits
                if not logits.requires_grad:
                    raise RuntimeError("The model output has no gradient; refusing to train.")
                loss = (
                    torch.nn.functional.cross_entropy(
                        logits[:, :-1, :].float().reshape(-1, logits.shape[-1]),
                        labels[:, -answer_tokens:].reshape(-1),
                    )
                    / args.accumulation
                )
            if not torch.isfinite(loss):
                raise RuntimeError("Non-finite loss; refusing to save a broken adapter.")
            scaler.scale(loss).backward()
            loss_accum += float(loss.detach())
            del loss, logits, labels, ids
            if args.full_tools:
                del past
        scaler.unscale_(optimizer)
        torch.nn.utils.clip_grad_norm_((p for p in model.parameters() if p.requires_grad), 1.0)
        scaler.step(optimizer)
        scaler.update()
        optimizer.zero_grad(set_to_none=True)
        print(
            f"step={step}/{args.max_steps} loss={loss_accum:.4f} "
            f"seconds={time.monotonic() - start:.1f}",
            flush=True,
        )
        if args.save_every > 0 and step % args.save_every == 0 and step < args.max_steps:
            checkpoint = args.output / f"checkpoint-{step}"
            checkpoint.mkdir(parents=True, exist_ok=True)
            model.save_pretrained(checkpoint)
            print("saved_checkpoint=", checkpoint, flush=True)
        loss_accum = 0.0
    for path, expected_hash in zip(dataset_paths, dataset_hashes, strict=True):
        if hashlib.sha256(path.read_bytes()).hexdigest() != expected_hash:
            raise RuntimeError(f"Training data changed during the run: {path}")
    for path, expected_hash in ((prompt_path, prompt_hash), (schema_path, schema_hash)):
        if hashlib.sha256(path.read_bytes()).hexdigest() != expected_hash:
            raise RuntimeError(f"Training prompt or schema changed during the run: {path}")
    args.output.mkdir(parents=True, exist_ok=True)
    model.save_pretrained(args.output)
    tokenizer.save_pretrained(args.output)
    (args.output / "training-run.json").write_text(
        json.dumps(
            {
                "base_model": MODEL,
                "training_data_sha256": dataset_hashes[0],
                "additional_data": [
                    {"path": str(dataset), "sha256": digest}
                    for dataset, digest in zip(
                        args.additional_data, dataset_hashes[1:], strict=True
                    )
                ],
                "tool_schema_sha256": schema_hash,
                "prompt_source_sha256": prompt_hash,
                "steps": args.max_steps,
                "accumulation": args.accumulation,
                "start_example": args.start_example,
                "focus_repeats": args.focus_repeats,
                "full_tools": args.full_tools,
                "train_suffix_tokens": args.train_suffix_tokens if args.full_tools else None,
                "prefix_chunk_tokens": args.prefix_chunk_tokens if args.full_tools else None,
                "memory_fraction": args.memory_fraction,
                "resume_adapter": str(args.resume_adapter) if args.resume_adapter else None,
                "examples": len(rows),
                "encoded_examples": len(examples),
                "seed": args.seed,
                "learning_rate": args.learning_rate,
                "elapsed_seconds": round(time.monotonic() - start, 1),
            },
            indent=2,
        ),
        encoding="utf-8",
    )
    print("saved_adapter=", args.output, flush=True)


if __name__ == "__main__":
    main()
