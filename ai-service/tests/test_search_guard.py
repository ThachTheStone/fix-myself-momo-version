from __future__ import annotations

import httpx
import pytest

from app.agent.search_intent import search_target
from app.config import Settings
from app.llm.router import LLMResponse, ToolCallSpec
from app.main import create_app
from tests.fake_be import create_fake_be_app
from tests.fake_llm import FakeLLM
from tests.test_phase1 import _parse_sse_frames


@pytest.mark.parametrize(
    "message",
    [
        "Tìm giúp mình task mua sữa với",
        "Tìm việc mua sữa",
        "Tìm công việc mua sữa.",
        "Tìm kiếm task mua sữa",
        "Tìm cho tôi việc mua sữa nhé",
        "Hãy tìm task mua sữa",
    ],
)
def test_simple_search_command(message: str) -> None:
    assert search_target(message) == "mua sữa"


@pytest.mark.parametrize(
    "message",
    [
        "Thêm việc tìm nhà trọ",
        "Tìm các task quá hạn",
        "Tìm việc quá hạn",
        "Tìm task đó",
        "Tìm việc mua sữa, nếu không có thì tạo",
        "Tìm việc mua sữa rồi xóa",
        "Tìm nhà trọ",
    ],
)
def test_other_requests_are_left_to_the_model(message: str) -> None:
    assert search_target(message) == ""


def _create(tool: str) -> LLMResponse:
    args = (
        '{"title": "mua sữa"}'
        if tool == "create_task"
        else '{"message": "mua sữa", "remindAt": "2099-01-01T08:00:00+07:00"}'
    )
    return LLMResponse(
        content="",
        tool_calls=[ToolCallSpec(id="1", name=tool, arguments=args)],
        model_target="small",
    )


async def _chat(
    message: str, responses: list[LLMResponse], *, enabled: bool, mode: str, titles: list[str]
):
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
    llm = FakeLLM(responses)
    settings = Settings(
        router_mode="small_only",
        small_search_guard=enabled,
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
                    json={"message": message, "autonomyMode": mode},
                    headers={"Authorization": "Bearer token"},
                )
    return _parse_sse_frames(response.text), state


def _text(frames) -> str:
    return "".join(data.get("delta", "") for event, data in frames if event == "text")


@pytest.mark.parametrize("tool", ["create_task", "create_reminder"])
@pytest.mark.parametrize("mode", ["ask_always", "auto"])
async def test_search_command_never_creates(tool: str, mode: str) -> None:
    frames, state = await _chat(
        "Tìm giúp mình task mua sữa với", [_create(tool)], enabled=True, mode=mode, titles=[]
    )
    assert "pending_action" not in [event for event, _ in frames]
    assert [d["tool"] for e, d in frames if e == "tool_done"] == ["search_tasks"]
    assert not state.tasks and not state.reminders
    assert "không thấy task" in _text(frames)


async def test_search_guard_lists_matches() -> None:
    frames, state = await _chat(
        "Tìm việc mua sữa", [_create("create_task")], enabled=True, mode="auto", titles=["mua sữa"]
    )
    assert "“mua sữa”" in _text(frames)
    assert len(state.tasks) == 1


async def test_create_after_a_search_is_also_blocked() -> None:
    search = LLMResponse(
        content="",
        tool_calls=[ToolCallSpec(id="0", name="search_tasks", arguments='{"query": "mua sữa"}')],
        model_target="small",
    )
    frames, state = await _chat(
        "Tìm việc mua sữa", [search, _create("create_task")], enabled=True, mode="auto", titles=[]
    )
    assert not state.tasks
    assert frames[-1][1]["toolCalls"] == 2


async def test_guard_off_keeps_model_behaviour() -> None:
    _, state = await _chat(
        "Tìm việc mua sữa",
        [_create("create_task"), LLMResponse(content="Xong.", model_target="small")],
        enabled=False,
        mode="auto",
        titles=[],
    )
    assert len(state.tasks) == 1


async def test_create_command_is_not_affected() -> None:
    _, state = await _chat(
        "Thêm việc mua sữa",
        [_create("create_task"), LLMResponse(content="Xong.", model_target="small")],
        enabled=True,
        mode="auto",
        titles=[],
    )
    assert len(state.tasks) == 1
