from __future__ import annotations

import httpx
import pytest
from pydantic import ValidationError

from app.agent.loop import run_tool
from app.config import Settings
from app.store.memory import InMemoryStore
from app.tools.be_client import BEClient
from app.tools.registry import ToolContext
from app.tools.schemas import StartFocusSessionArgs
from app.tools.server_tools import build_p0_registry
from tests.fake_be import create_fake_be_app
from tests.test_phase2 import FIXED_NOW, approve_event


@pytest.mark.parametrize("duration", [0, -1, True, "25"])
def test_focus_duration_must_be_positive_integer(duration: object) -> None:
    with pytest.raises(ValidationError):
        StartFocusSessionArgs.model_validate({"durationMin": duration})


@pytest.mark.parametrize("mode", ["ask_always", "auto"])
async def test_focus_respects_mode_and_emits_client_action(mode: str) -> None:
    be_app, state = create_fake_be_app()
    state.tasks["t1"] = {"id": "t1", "owner": "tok-1", "title": "Viết báo cáo"}
    store = InMemoryStore()
    registry = build_p0_registry()
    settings = Settings(router_mode="small_only", be_base_url="http://fake-be")
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=be_app)) as http_client:
        be = BEClient(http_client, base_url="http://fake-be")
        ctx = ToolContext(user_id="u1", jwt="tok-1", turn_id="turn-1", be=be)
        result = await run_tool(
            registry=registry,
            store=store,
            settings=settings,
            tool_name="start_focus_session",
            raw_args={"durationMin": 25, "taskId": "t1"},
            ctx=ctx,
            mode=mode,
            source="chat",
            now=FIXED_NOW,
        )
        events = result.events
        if mode == "ask_always":
            assert not state.focus_sessions
            assert [event.event for event in events] == ["pending_action"]
            assert events[0].data["title"] == "Xác nhận phiên tập trung"
            assert events[0].data["preview"]["items"][0] == {
                "label": "Tập trung 25 phút",
                "taskId": "t1",
            }
            events = await approve_event(
                events[0], store=store, registry=registry, settings=settings, be_client=be
            )
        assert len(state.focus_sessions) == 1
        done = next(event for event in events if event.event == "tool_done")
        assert done.data["undoable"] is False
        action = next(event for event in events if event.event == "client_action")
        assert action.data["type"] == "start_focus"
        assert action.data["payload"]["durationMin"] == 25
        assert action.data["payload"]["taskTitle"] == "Viết báo cáo"
        assert state.captured_headers[-1]["idempotency_key"]


async def test_focus_missing_duration_does_not_write() -> None:
    be_app, state = create_fake_be_app()
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=be_app)) as client:
        result = await run_tool(
            registry=build_p0_registry(),
            store=InMemoryStore(),
            settings=Settings(router_mode="small_only", be_base_url="http://fake-be"),
            tool_name="start_focus_session",
            raw_args={},
            ctx=ToolContext(
                user_id="u1",
                jwt="tok-1",
                turn_id="turn-1",
                be=BEClient(client, base_url="http://fake-be"),
            ),
            mode="auto",
            source="chat",
            now=FIXED_NOW,
        )
    assert not state.focus_sessions
    assert not any(event.event == "client_action" for event in result.events)


async def test_proactive_focus_always_waits_for_approval() -> None:
    be_app, state = create_fake_be_app()
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=be_app)) as client:
        result = await run_tool(
            registry=build_p0_registry(),
            store=InMemoryStore(),
            settings=Settings(router_mode="small_only", be_base_url="http://fake-be"),
            tool_name="start_focus_session",
            raw_args={"durationMin": 25},
            ctx=ToolContext(
                user_id="u1",
                jwt="tok-1",
                turn_id="turn-1",
                be=BEClient(client, base_url="http://fake-be"),
            ),
            mode="auto",
            source="proactive",
            now=FIXED_NOW,
        )
    assert not state.focus_sessions
    assert [event.event for event in result.events] == ["pending_action"]


async def test_focus_retry_reuses_backend_idempotency_key() -> None:
    be_app, state = create_fake_be_app()
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=be_app)) as client:
        be = BEClient(client, base_url="http://fake-be")
        ctx = ToolContext(user_id="u1", jwt="tok-1", turn_id="turn-1", be=be)
        kwargs = dict(
            registry=build_p0_registry(),
            store=InMemoryStore(),
            settings=Settings(router_mode="small_only", be_base_url="http://fake-be"),
            tool_name="start_focus_session",
            raw_args={"durationMin": 25},
            ctx=ctx,
            mode="auto",
            source="chat",
            now=FIXED_NOW,
        )
        first = await run_tool(**kwargs)
        second = await run_tool(**kwargs)
    first_id = next(
        e.data["payload"]["sessionId"] for e in first.events if e.event == "client_action"
    )
    second_id = next(
        e.data["payload"]["sessionId"] for e in second.events if e.event == "client_action"
    )
    assert first_id == second_id
    assert len(state.focus_sessions) == 1
    assert (
        state.captured_headers[0]["idempotency_key"] == state.captured_headers[1]["idempotency_key"]
    )
