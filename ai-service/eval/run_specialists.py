"""Compare a real two-model dispatcher using the same eval and all tool schemas."""

from __future__ import annotations

import argparse
import asyncio
import json
from pathlib import Path

from app.config import Settings
from app.llm.router import ModelRouter
from app.llm.specialists import SpecialistRouter, ToolFirstRouter
from app.llm.xlam import XLAMRouter
from eval.run_eval import run_eval


async def run(args: argparse.Namespace) -> None:
    def router(name: str) -> ModelRouter:
        return ModelRouter(
            Settings(router_mode="small_only", small_model_name=name, small_timeout_s=args.timeout)
        )

    tool_router = router(args.tool_model)
    tool_router = XLAMRouter(tool_router) if args.xlam else tool_router
    if args.strategy == "tool-only":
        specialist = tool_router
    else:
        cls = SpecialistRouter if args.strategy == "classifier" else ToolFirstRouter
        specialist = cls(router(args.dialogue_model), tool_router)
    result = await run_eval(
        cases_path=args.cases,
        out_path=args.out,
        target_model="small",
        model_name_override=args.tool_model,
        limit=args.limit,
        timeout_s=args.timeout,
        router_override=specialist,
        use_policy_hint=args.policy_hint,
        use_policy_examples=args.policy_examples,
    )
    result["dialogueModel"] = None if args.strategy == "tool-only" else args.dialogue_model
    result["strategy"] = args.strategy
    result["xlamAdapter"] = args.xlam
    result["decisions"] = getattr(specialist, "decisions", [])
    args.out.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    if args.strategy != "tool-only":
        print(f"Dialogue model: {args.dialogue_model}")
    print(f"Tool model: {args.tool_model}")
    print(
        f"tool={result['toolCorrect']}/{result['total']}, "
        f"args={result['argsCorrect']}/{result['total']}, "
        f"p50={result['p50Seconds']}s, p95={result['p95Seconds']}s"
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--dialogue-model", default="qwen2.5:1.5b")
    parser.add_argument("--tool-model", default="fix-myself-qwen25-v4-q4")
    parser.add_argument("--cases", type=Path, default=Path("training/dev-20.jsonl"))
    parser.add_argument("--out", type=Path, default=Path("eval/report-specialists.json"))
    parser.add_argument("--limit", type=int)
    parser.add_argument("--timeout", type=float, default=180)
    parser.add_argument("--policy-hint", action="store_true", help="Try approval policy guidance")
    parser.add_argument("--policy-examples", action="store_true", help="Try approval Q&A examples")
    parser.add_argument(
        "--strategy", choices=["classifier", "tool-first", "tool-only"], default="classifier"
    )
    parser.add_argument("--xlam", action="store_true", help="Use xLAM's JSON call format")
    asyncio.run(run(parser.parse_args()))
