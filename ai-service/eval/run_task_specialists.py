"""Measure two live Ollama models through the experimental task specialist router."""

from __future__ import annotations

import argparse
import asyncio
import json
from pathlib import Path

from app.config import Settings
from app.llm.router import ModelRouter
from app.llm.specialists import TaskSpecialistRouter
from eval.run_eval import run_eval


async def run(
    base_name: str,
    priority_name: str,
    fallback_name: str | None,
    cases: Path,
    out: Path,
    limit: int | None,
):
    def make_router(name: str) -> ModelRouter:
        return ModelRouter(
            Settings(
                router_mode="small_only",
                small_model_name=name,
                small_recover_tool_calls=True,
                small_max_concurrency=1,
            )
        )

    router = TaskSpecialistRouter(
        make_router(base_name),
        make_router(priority_name),
        make_router(fallback_name) if fallback_name else None,
    )
    report = await run_eval(
        cases_path=cases,
        out_path=out,
        target_model="small",
        model_name_override=base_name,
        limit=limit,
        timeout_s=120,
        router_override=router,
        recover_tool_calls=True,
    )
    report["specialistModelName"] = priority_name
    report["fallbackModelName"] = fallback_name
    report["router"] = "priority_specialist_v1"
    await asyncio.to_thread(
        out.write_text, json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(f"Two-model live evaluation: {base_name} / {priority_name}")
    print(
        f"tool={report['toolCorrect']}/{report['total']}; "
        f"args={report['argsCorrect']}/{report['total']}; "
        f"p50={report['p50Seconds']}s; p95={report['p95Seconds']}s"
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--base", required=True)
    parser.add_argument("--priority", required=True)
    parser.add_argument("--fallback")
    parser.add_argument("--cases", required=True, type=Path)
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--limit", type=int)
    args = parser.parse_args()
    asyncio.run(run(args.base, args.priority, args.fallback, args.cases, args.out, args.limit))
