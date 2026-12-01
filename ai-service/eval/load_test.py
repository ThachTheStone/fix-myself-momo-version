"""Small local inference load probe; does not execute any returned tool calls."""

from __future__ import annotations

import argparse
import asyncio
import json
import time
from datetime import datetime
from pathlib import Path

from app.agent.prompt import build_system_prompt
from app.config import Settings
from app.llm.router import ModelRouter
from app.tools.server_tools import build_p0_registry


async def probe(args: argparse.Namespace) -> dict:
    settings = Settings(
        router_mode="small_only",
        small_model_name=args.model,
        small_timeout_s=args.timeout,
        small_queue_timeout_s=args.timeout * args.concurrency,
        small_max_concurrency=1,
    )
    router = ModelRouter(settings)
    tools = build_p0_registry().specs()
    messages = [
        {
            "role": "system",
            "content": build_system_prompt(datetime.fromisoformat("2027-04-07T08:00:00+07:00")),
        },
        {"role": "user", "content": "Thêm task kiểm tra tài liệu ngày mai"},
    ]

    async def one() -> dict:
        started = time.monotonic()
        try:
            response = await router.complete(messages, tools)
            return {
                "seconds": round(time.monotonic() - started, 3),
                "toolNames": [call.name for call in response.tool_calls],
                "error": None,
            }
        except Exception as exc:
            return {"seconds": round(time.monotonic() - started, 3), "error": type(exc).__name__}

    start = time.monotonic()
    results = await asyncio.gather(*(one() for _ in range(args.concurrency)))
    elapsed = time.monotonic() - start
    return {
        "model": args.model,
        "requests": args.concurrency,
        "smallMaxConcurrency": 1,
        "elapsedSeconds": round(elapsed, 3),
        "successfulResponses": sum(row["error"] is None for row in results),
        "results": results,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--model", required=True)
    parser.add_argument("--concurrency", type=int, default=5)
    parser.add_argument("--timeout", type=float, default=180.0)
    parser.add_argument("--out", type=Path, default=Path("eval/report-load.json"))
    args = parser.parse_args()
    if args.concurrency < 1 or args.timeout <= 0:
        parser.error("concurrency and timeout must be positive")
    report = asyncio.run(probe(args))
    args.out.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2))
