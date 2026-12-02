"""Exercise the experimental two-model router through the actual agent and fake backend."""

from __future__ import annotations

import argparse
import asyncio
import json

import httpx

from app.config import Settings
from app.llm.router import ModelRouter
from app.llm.specialists import TaskSpecialistRouter
from app.main import create_app
from tests.fake_be import create_fake_be_app
from tests.test_phase1 import _parse_sse_frames


async def run(base_name: str, priority_name: str) -> dict:
    backend_app, state = create_fake_be_app()
    settings = Settings(
        router_mode="small_only",
        small_model_name=base_name,
        small_recover_tool_calls=True,
        small_max_concurrency=1,
        be_base_url="http://fake-be",
        supabase_db_url="",
    )
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=backend_app)) as backend:
        app = create_app(settings=settings, http_client=backend)
        async with app.router.lifespan_context(app):
            priority_settings = settings.model_copy(update={"small_model_name": priority_name})
            app.state.router = TaskSpecialistRouter(
                app.state.router, ModelRouter(priority_settings)
            )

            async def verify(_: str) -> str:
                return "smoke-user"

            app.state.identity_verifier = verify
            results = {}
            async with httpx.AsyncClient(
                transport=httpx.ASGITransport(app=app), base_url="http://test"
            ) as client:
                for mode in ("ask_always", "auto"):
                    response = await client.post(
                        "/ai/chat",
                        json={"message": "Tạo task mua sữa ưu tiên 2", "autonomyMode": mode},
                        headers={"Authorization": "Bearer smoke-token"},
                        timeout=300,
                    )
                    events = [event for event, _ in _parse_sse_frames(response.text)]
                    results[mode] = {
                        "status": response.status_code,
                        "events": events,
                        "tasks": [
                            {"title": t.get("title"), "priority": t.get("priority")}
                            for t in state.tasks.values()
                        ],
                    }
    passed = (
        results["ask_always"]["status"] == 200
        and "pending_action" in results["ask_always"]["events"]
        and not results["ask_always"]["tasks"]
        and results["auto"]["status"] == 200
        and "tool_done" in results["auto"]["events"]
        and results["auto"]["tasks"] == [{"title": "mua sữa", "priority": 2}]
    )
    return {"passed": passed, "results": results}


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--base", required=True)
    parser.add_argument("--priority", required=True)
    args = parser.parse_args()
    report = asyncio.run(run(args.base, args.priority))
    print(json.dumps(report, ensure_ascii=True, indent=2))
    raise SystemExit(0 if report["passed"] else 1)
