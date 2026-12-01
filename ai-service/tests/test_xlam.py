import pytest

from app.llm.router import LLMResponse
from app.llm.xlam import XLAMRouter
from tests.test_specialists import FakeRouter


@pytest.mark.parametrize(
    "content,expected",
    [
        ('[{"name":"create_task","arguments":{"title":"x"}}]', True),
        ('[{"name":"delete_everything","arguments":{}}]', False),
        ('[{"name":"create_task","arguments":"bad"}]', False),
        ('[{"name":"create_task","arguments":{},"extra":true}]', False),
        ('[{"name":[],"arguments":{}}]', False),
        ('{"name":"create_task","arguments":{}}', False),
        ("Tôi cần thêm thông tin.", False),
    ],
)
async def test_only_valid_json_calls_use_offered_names(content, expected):
    router = XLAMRouter(FakeRouter(LLMResponse(content=content)))
    response = await router.complete(
        [{"role": "user", "content": "test"}],
        [{"type": "function", "function": {"name": "create_task", "parameters": {}}}],
    )
    assert bool(response.tool_calls) is expected


async def test_system_context_and_schemas_share_one_system_message():
    model = FakeRouter(LLMResponse(content="Xin chào"))
    router = XLAMRouter(model)
    await router.complete(
        [{"role": "system", "content": "Time context"}, {"role": "user", "content": "test"}],
        [{"type": "function", "function": {"name": "create_task", "parameters": {}}}],
    )
    messages, tools = model.calls[0]
    assert [message["role"] for message in messages] == ["system", "user"]
    assert "Time context" in messages[0]["content"]
    assert "create_task" in messages[0]["content"]
    assert tools == []
