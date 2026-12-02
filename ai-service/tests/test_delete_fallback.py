from __future__ import annotations

import httpx
import pytest

from app.agent.delete_intent import delete_target
from app.config import Settings
from app.llm.router import LLMResponse, ToolCallSpec
from app.main import create_app
from tests.fake_be import create_fake_be_app
from tests.fake_llm import FakeLLM
from tests.test_phase1 import _parse_sse_frames


@pytest.mark.parametrize(
    "message",
    [
        "Xóa việc mua sữa",
        "Xoá công việc mua sữa",
        "Xóa task mua sữa.",
        "Xóa việc mua sữa đi",
        "Xóa giúp mình việc mua sữa",
        "Xóa mua sữa khỏi danh sách",
    ],
)
def test_simple_delete_command(message: str) -> None:
    assert delete_target(message) == "mua sữa"


@pytest.mark.parametrize(
    "message",
    [
        "Xóa tất cả việc",
        "Xóa hết task đã xong",
        "Xóa việc đã xong",
        "Xóa việc này",
        "Xóa task đó đi",
        "Xóa lời nhắc uống thuốc",
        "Xóa việc mua sữa và gọi mẹ",
        "Xóa lịch sử trò chuyện",
        "Đừng xóa việc mua sữa",
        "Tôi có nên xóa việc mua sữa không",
    ],
)
def test_other_requests_are_left_to_the_model(message: str) -> None:
    assert delete_target(message) == ""


@pytest.mark.parametrize(
    ("titles", "enabled", "pending", "reply"),
    [
        (["mua sữa"], True, True, "chờ bạn duyệt"),
        (["mua sữa", "mua sữa chua"], True, False, "muốn xoá task nào"),
        (["mua sữa chua"], True, False, "muốn xoá task nào"),
        ([], True, False, "không thấy task"),
        (["mua sữa"], False, False, "Xong."),
    ],
)
@pytest.mark.parametrize("mode", ["ask_always", "auto"])
async def test_delete_without_tool_call(
    titles: list[str], enabled: bool, pending: bool, reply: str, mode: str
) -> None:
    backend_app, state = create_fake_be_app()
    for index, title in enumerate(titles):
        task_id = f"00000000-0000-0000-0000-{index:012d}"
        state.tasks[task_id] = {
            "id": task_id,
            "owner": "token",
            "title": title,
            "status": "todo",
            "priority": 3,
        }
    settings = Settings(
        router_mode="small_only",
        small_delete_fallback=enabled,
        be_base_url="http://fake-be",
        supabase_db_url="",
    )
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=backend_app)) as backend:
        app = create_app(settings=settings, llm_client=FakeLLM(), http_client=backend)
        async with app.router.lifespan_context(app):

            async def verify(_: str) -> str:
                return "user"

            app.state.identity_verifier = verify
            async with httpx.AsyncClient(
                transport=httpx.ASGITransport(app=app), base_url="http://test"
            ) as client:
                response = await client.post(
                    "/ai/chat",
                    json={"message": "Xóa việc mua sữa", "autonomyMode": mode},
                    headers={"Authorization": "Bearer token"},
                )
    frames = _parse_sse_frames(response.text)
    assert ("pending_action" in [event for event, _ in frames]) is pending
    assert reply in "".join(data.get("delta", "") for event, data in frames if event == "text")
    assert len(state.tasks) == len(titles)  # nothing is deleted without approval


async def test_delete_call_without_task_id_triggers_search() -> None:
    backend_app, state = create_fake_be_app()
    task_id = "00000000-0000-0000-0000-000000000001"
    state.tasks[task_id] = {
        "id": task_id,
        "owner": "token",
        "title": "mua sữa",
        "status": "todo",
        "priority": 3,
    }
    llm = FakeLLM(
        [
            LLMResponse(
                content="",
                tool_calls=[ToolCallSpec(id="1", name="delete_task", arguments="{}")],
                model_target="small",
            )
        ]
    )
    settings = Settings(
        router_mode="small_only",
        small_delete_fallback=True,
        be_base_url="http://fake-be",
        supabase_db_url="",
    )
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=backend_app)) as backend:
        app = create_app(settings=settings, llm_client=llm, http_client=backend)
        async with app.router.lifespan_context(app):

            async def verify(_: str) -> str:
                return "user"

            app.state.identity_verifier = verify
            async with httpx.AsyncClient(
                transport=httpx.ASGITransport(app=app), base_url="http://test"
            ) as client:
                response = await client.post(
                    "/ai/chat",
                    json={"message": "Xóa việc mua sữa", "autonomyMode": "auto"},
                    headers={"Authorization": "Bearer token"},
                )
    frames = _parse_sse_frames(response.text)
    assert "pending_action" in [event for event, _ in frames]
    assert task_id in state.tasks
    assert len(llm.calls) == 1
