import json
from datetime import datetime
from zoneinfo import ZoneInfo

import httpx
import pytest

from app.agent.loop import run_tool
from app.config import Settings
from app.llm.router import LLMResponse, ToolCallSpec
from app.store.memory import InMemoryStore
from app.tools.be_client import BEClient
from app.tools.registry import ToolContext
from app.tools.server_tools import build_p0_registry
from eval.run_eval import _collect_calls
from tests.fake_be import create_fake_be_app


@pytest.mark.parametrize(
    "tasks",
    [[], [{"id": "task-1", "owner": "jwt", "title": "báo cáo", "status": "todo"}]],
)
async def test_eval_search_fixture_matches_real_agent_tool_envelope(tasks):
    class Router:
        def __init__(self):
            self.messages = None

        async def complete(self, messages, tools, **kwargs):
            if self.messages is None:
                self.messages = []
                return LLMResponse(
                    tool_calls=[
                        ToolCallSpec(id="1", name="search_tasks", arguments={"query": "báo cáo"})
                    ]
                )
            self.messages = list(messages)
            return LLMResponse(content="Không tìm thấy công việc.")

    router = Router()
    row = {
        "group": "multi_step",
        "expect": [{"tool": "search_tasks", "args": {"query": "báo cáo"}}],
        "tool_results": [{"tasks": tasks}],
    }
    await _collect_calls(
        router, [{"role": "user", "content": "Tìm báo cáo"}], [], row, [], 1, "small"
    )
    fixture_content = json.loads(router.messages[-1]["content"])

    backend, state = create_fake_be_app()
    state.tasks = {task["id"]: task for task in tasks}
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=backend)) as client:
        result = await run_tool(
            registry=build_p0_registry(),
            store=InMemoryStore(),
            settings=Settings(),
            tool_name="search_tasks",
            raw_args={"query": "báo cáo"},
            ctx=ToolContext(
                user_id="u", jwt="jwt", turn_id="t", be=BEClient(client, "http://fake")
            ),
            mode="auto",
            source="chat",
            now=datetime(2026, 11, 27, tzinfo=ZoneInfo("Asia/Ho_Chi_Minh")),
        )
    assert fixture_content == json.loads(result.for_model) == {"data": tasks}
