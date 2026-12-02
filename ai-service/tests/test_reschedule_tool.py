from __future__ import annotations

import httpx
import pytest
from pydantic import ValidationError

from app.agent.loop import handle_turn, run_tool
from app.config import Settings
from app.llm.router import LLMResponse, ModelRouter, ToolCallSpec
from app.store.memory import InMemoryStore
from app.tools.be_client import BEClient, BEError
from app.tools.registry import ToolContext
from app.tools.schemas import RescheduleTasksArgs
from app.tools.server_tools import build_p0_registry
from tests.fake_be import create_fake_be_app
from tests.fake_llm import FakeLLM
from tests.test_phase2 import FIXED_NOW, approve_event


def test_reschedule_rejects_past_deadline() -> None:
    with pytest.raises(ValidationError):
        RescheduleTasksArgs.model_validate(
            {"items": [{"taskId": "t1", "deadline": "2026-11-26T10:00:00"}]},
            context={"now": FIXED_NOW},
        )


def test_reschedule_rejects_duplicate_tasks() -> None:
    with pytest.raises(ValidationError):
        RescheduleTasksArgs.model_validate(
            {
                "items": [
                    {"taskId": "t1", "deadline": "2026-11-28T10:00:00"},
                    {"taskId": "t1", "deadline": "2026-11-29T10:00:00"},
                ]
            },
            context={"now": FIXED_NOW},
        )


@pytest.mark.parametrize("mode", ["ask_always", "by_risk", "auto"])
async def test_reschedule_approval_and_undo(mode: str) -> None:
    app, state = create_fake_be_app()
    state.tasks["t1"] = {"id": "t1", "owner": "tok-1", "title": "Báo cáo", "deadline": None}
    store, registry = InMemoryStore(), build_p0_registry()
    settings = Settings(router_mode="small_only", be_base_url="http://fake-be")
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app)) as client:
        be = BEClient(client, base_url="http://fake-be")
        ctx = ToolContext(user_id="u1", jwt="tok-1", turn_id="turn-1", be=be)
        result = await run_tool(
            registry=registry,
            store=store,
            settings=settings,
            tool_name="reschedule_tasks",
            raw_args={"items": [{"taskId": "t1", "deadline": "2026-11-28T09:00:00"}]},
            ctx=ctx,
            mode=mode,
            source="chat",
            now=FIXED_NOW,
        )
        if mode != "auto":
            assert state.tasks["t1"]["deadline"] is None
            assert result.events[0].event == "pending_action"
            assert result.events[0].data["preview"]["kind"] == "diff"
            events = await approve_event(
                result.events[0], store=store, registry=registry, settings=settings, be_client=be
            )
        else:
            events = result.events
        assert state.tasks["t1"]["deadline"] == "2026-11-28T09:00:00+07:00"
        assert next(e for e in events if e.event == "tool_done").data["undoable"]
        await be.request("POST", "/api/actions/undo-turn/turn-1", jwt="tok-1", turn_id="undo")
        assert state.tasks["t1"]["deadline"] is None


async def test_reschedule_is_atomic_when_task_is_missing() -> None:
    app, state = create_fake_be_app()
    state.tasks["t1"] = {"id": "t1", "owner": "tok-1", "title": "A", "deadline": None}
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app)) as client:
        ctx = ToolContext(
            user_id="u1",
            jwt="tok-1",
            turn_id="turn-1",
            be=BEClient(client, base_url="http://fake-be"),
        )
        with pytest.raises(BEError):
            await run_tool(
                registry=build_p0_registry(),
                store=InMemoryStore(),
                settings=Settings(router_mode="small_only", be_base_url="http://fake-be"),
                tool_name="reschedule_tasks",
                raw_args={
                    "items": [
                        {"taskId": "t1", "deadline": "2026-11-28T09:00:00"},
                        {"taskId": "missing", "deadline": "2026-11-28T10:00:00"},
                    ]
                },
                ctx=ctx,
                mode="auto",
                source="chat",
                now=FIXED_NOW,
            )
    assert state.tasks["t1"]["deadline"] is None


@pytest.mark.parametrize("tool_name", ["reschedule_tasks", "reprioritize_tasks"])
@pytest.mark.parametrize("mode", ["hybrid", "small_only"])
async def test_large_batch_routes_to_cloud_before_execution(tool_name: str, mode: str) -> None:
    app, state = create_fake_be_app()
    items = [
        {"taskId": str(i), "priority": 1, "deadline": "2026-11-28T09:00:00+07:00"} for i in range(6)
    ]
    llm = FakeLLM(
        responses=[
            LLMResponse(
                tool_calls=[ToolCallSpec(id="x", name=tool_name, arguments={"items": items})]
            ),
            LLMResponse(content="Đã chuyển yêu cầu tới model cloud."),
        ]
    )
    settings = Settings(router_mode=mode, be_base_url="http://fake-be")
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app)) as client:
        events = [
            event
            async for event in handle_turn(
                user_id="u1",
                jwt="tok-1",
                message="Dời hạn các task",
                conversation_id="c1",
                settings=settings,
                store=InMemoryStore(),
                router=ModelRouter(settings, client=llm),
                registry=build_p0_registry(),
                be=BEClient(client, base_url="http://fake-be"),
                autonomy_mode="auto",
                now=FIXED_NOW,
            )
        ]
    assert not state.action_logs
    assert not any(event.event == "tool_done" for event in events)
    assert [call["target"] for call in llm.calls] == (
        ["small", "cloud"] if mode == "hybrid" else ["small"]
    )
    assert any(event.event == ("done" if mode == "hybrid" else "error") for event in events)


async def test_cloud_can_execute_large_batch_after_reroute() -> None:
    app, state = create_fake_be_app()
    for i in range(6):
        state.tasks[str(i)] = {"id": str(i), "owner": "tok-1", "title": str(i), "deadline": None}
    items = [{"taskId": str(i), "deadline": "2026-11-28T09:00:00+07:00"} for i in range(6)]
    calls = 0

    def respond(messages, tools, target):
        nonlocal calls
        calls += 1
        if calls <= 2:
            assert not state.action_logs
            return LLMResponse(
                tool_calls=[
                    ToolCallSpec(id="batch", name="reschedule_tasks", arguments={"items": items})
                ]
            )
        return LLMResponse(content="Đã dời hạn.")

    llm = FakeLLM(handler=respond)
    settings = Settings(router_mode="hybrid", be_base_url="http://fake-be")
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app)) as client:
        events = [
            event
            async for event in handle_turn(
                user_id="u1",
                jwt="tok-1",
                message="Dời hạn các task",
                conversation_id="c1",
                settings=settings,
                store=InMemoryStore(),
                router=ModelRouter(settings, client=llm),
                registry=build_p0_registry(),
                be=BEClient(client, base_url="http://fake-be"),
                autonomy_mode="auto",
                now=FIXED_NOW,
            )
        ]
    assert [call["target"] for call in llm.calls] == ["small", "cloud", "cloud"]
    assert len(state.action_logs) == 1
    assert all(task["deadline"] == "2026-11-28T09:00:00+07:00" for task in state.tasks.values())
    assert any(event.event == "tool_done" for event in events)


async def test_large_batch_does_not_run_when_cloud_unavailable() -> None:
    app, state = create_fake_be_app()
    items = [{"taskId": str(i), "deadline": "2026-11-28T09:00:00+07:00"} for i in range(6)]
    llm = FakeLLM(
        responses=[
            LLMResponse(
                tool_calls=[
                    ToolCallSpec(id="batch", name="reschedule_tasks", arguments={"items": items})
                ]
            ),
            ConnectionError("cloud down"),
            ConnectionError("backup down"),
        ]
    )
    settings = Settings(router_mode="hybrid", be_base_url="http://fake-be")
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app)) as client:
        events = [
            event
            async for event in handle_turn(
                user_id="u1",
                jwt="tok-1",
                message="Dời hạn các task",
                conversation_id="c1",
                settings=settings,
                store=InMemoryStore(),
                router=ModelRouter(settings, client=llm),
                registry=build_p0_registry(),
                be=BEClient(client, base_url="http://fake-be"),
                autonomy_mode="auto",
                now=FIXED_NOW,
            )
        ]
    assert [call["target"] for call in llm.calls] == ["small", "cloud", "cloud_backup"]
    assert not state.action_logs
    assert any(e.event == "error" and e.data["code"] == "MODEL_UNAVAILABLE" for e in events)
