"""Exercise the real Ollama model and chat API against an in-memory fake backend."""

from __future__ import annotations

import argparse
import asyncio
import json

import httpx

from app.config import Settings
from app.main import create_app
from tests.fake_be import create_fake_be_app
from tests.test_phase1 import _parse_sse_frames


async def run(model: str) -> dict:
    fake_backend, state = create_fake_be_app()
    settings = Settings(
        router_mode="small_only",
        small_model_name=model,
        be_base_url="http://fake-be",
        supabase_db_url="",
        max_tool_steps=2,
    )
    results = {}
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=fake_backend)) as backend:
        app = create_app(settings=settings, http_client=backend)
        async with app.router.lifespan_context(app):

            async def verify(_: str) -> str:
                return "smoke-user"

            app.state.identity_verifier = verify
            async with httpx.AsyncClient(
                transport=httpx.ASGITransport(app=app), base_url="http://test"
            ) as client:
                for mode in ("ask_always", "auto"):
                    response = await client.post(
                        "/ai/chat",
                        json={"message": "Tạo task mua sữa", "autonomyMode": mode},
                        headers={"Authorization": "Bearer smoke-token"},
                        timeout=300,
                    )
                    frames = _parse_sse_frames(response.text)
                    events = [event for event, _ in frames]
                    results[mode] = {
                        "status": response.status_code,
                        "events": events,
                        "tasks": [task.get("title") for task in state.tasks.values()],
                    }
    results["passed"] = (
        results["ask_always"]["status"] == 200
        and "pending_action" in results["ask_always"]["events"]
        and not results["ask_always"]["tasks"]
        and results["auto"]["status"] == 200
        and "tool_done" in results["auto"]["events"]
        and len(results["auto"]["tasks"]) == 1
        and results["auto"]["tasks"][0].casefold() == "mua sữa"
    )
    return results


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--model", required=True)
    args = parser.parse_args()
    report = asyncio.run(run(args.model))
    print(json.dumps(report, ensure_ascii=False, indent=2))
    raise SystemExit(0 if report["passed"] else 1)
