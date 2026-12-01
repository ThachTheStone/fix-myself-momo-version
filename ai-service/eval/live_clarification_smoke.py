"""Check incomplete requests through the chat API with Ollama and a fake backend."""

from __future__ import annotations

import argparse
import asyncio
import json

import httpx

from app.config import Settings
from app.main import create_app
from eval.run_eval import _score_clarification
from tests.fake_be import create_fake_be_app
from tests.test_phase1 import _parse_sse_frames


async def run(model: str) -> dict:
    backend_app, state = create_fake_be_app()
    settings = Settings(
        router_mode="small_only",
        small_model_name=model,
        be_base_url="http://fake-be",
        supabase_db_url="",
        small_recover_tool_calls=True,
        max_tool_steps=2,
    )
    results = []
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=backend_app)) as backend:
        app = create_app(settings=settings, http_client=backend)
        async with app.router.lifespan_context(app):

            async def verify(_: str) -> str:
                return "smoke-user"

            app.state.identity_verifier = verify
            async with httpx.AsyncClient(
                transport=httpx.ASGITransport(app=app), base_url="http://test"
            ) as client:
                for mode in ("ask_always", "auto"):
                    for message in (
                        "Tạo một lời nhắc chưa có thời gian.",
                        "Tạo một việc, để trống tên trước.",
                    ):
                        before = (len(state.tasks), len(state.reminders))
                        response = await client.post(
                            "/ai/chat",
                            json={"message": message, "autonomyMode": mode},
                            headers={"Authorization": "Bearer smoke-token"},
                            timeout=300,
                        )
                        frames = _parse_sse_frames(response.text)
                        events = [event for event, _ in frames]
                        text = "".join(
                            str(data.get("delta", "")) for event, data in frames if event == "text"
                        )
                        after = (len(state.tasks), len(state.reminders))
                        passed = (
                            response.status_code == 200
                            and before == after
                            and "tool_done" not in events
                            and "pending_action" not in events
                            and bool(
                                _score_clarification(
                                    {"group": "refuse_or_ask", "expect": []}, text, []
                                )
                            )
                        )
                        results.append(
                            {
                                "mode": mode,
                                "message": message,
                                "text": text,
                                "events": events,
                                "passed": passed,
                            }
                        )
    return {"passed": all(result["passed"] for result in results), "results": results}


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--model", required=True)
    args = parser.parse_args()
    report = asyncio.run(run(args.model))
    print(json.dumps(report, ensure_ascii=True, indent=2))
    raise SystemExit(0 if report["passed"] else 1)
