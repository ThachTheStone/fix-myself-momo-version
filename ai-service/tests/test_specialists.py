import pytest

from app.llm.router import LLMResponse, ToolCallSpec
from app.llm.specialists import (
    SpecialistRouter,
    TaskSpecialistRouter,
    ToolFirstRouter,
    personal_task_read,
    priority_specialist_route,
)


@pytest.mark.parametrize(
    "message, expected",
    [
        ("Tạo task soạn báo cáo ưu tiên 2", True),
        ("Thêm việc đọc sách ước lượng 30 phút", True),
        ("Việc gấp: gửi báo cáo", True),
        ("Tạo task báo cáo ưu tiên cao ngày mai", False),
        ("Tạo task báo cáo ưu tiên cao tối mai", False),
        ("Tạo task báo cáo ưu tiên cao t4", False),
        ("Tìm task ưu tiên cao", False),
        ("Ưu tiên nghĩa là gì?", False),
        ("Tạo việc tập thể dục ngày mai", False),
    ],
)
def test_priority_specialist_route_requires_explicit_unambiguous_creation(message, expected):
    assert priority_specialist_route(message) is expected


class FakeRouter:
    def __init__(self, *responses):
        self.responses = list(responses)
        self.calls = []

    async def complete(self, messages, tools, **kwargs):
        self.calls.append((messages, tools))
        response = self.responses.pop(0)
        if isinstance(response, Exception):
            raise response
        return response


async def test_task_specialist_routes_and_falls_back_without_executing_tools():
    base = FakeRouter(LLMResponse(content="base"), LLMResponse(content="fallback"))
    priority = FakeRouter(LLMResponse(content="specialist"), RuntimeError("unavailable"))
    router = TaskSpecialistRouter(base, priority)
    tools = [{"type": "function"}]
    assert (
        await router.complete([{"role": "user", "content": "Tìm task"}], tools)
    ).content == "base"
    message = [{"role": "user", "content": "Tạo task báo cáo ưu tiên 2"}]
    assert (await router.complete(message, tools)).content == "specialist"
    assert (await router.complete(message, tools)).content == "fallback"


async def test_task_specialist_keeps_same_model_after_tool_result():
    base = FakeRouter()
    priority = FakeRouter(LLMResponse(content="specialist"))
    router = TaskSpecialistRouter(base, priority)
    messages = [
        {"role": "user", "content": "Tạo task báo cáo ưu tiên 2"},
        {"role": "assistant", "content": ""},
        {"role": "tool", "content": "{}"},
    ]
    result = await router.complete(messages, [{"type": "function"}])
    assert result.content == "specialist"
    assert not base.calls


async def test_task_specialist_retries_empty_and_changed_content_with_fallback():
    base = FakeRouter(
        LLMResponse(),
        LLMResponse(
            tool_calls=[
                ToolCallSpec(id="1", name="create_task", arguments={"title": "đổi nội dung"})
            ]
        ),
        LLMResponse(content="Bạn muốn tạo việc gì?"),
    )
    fallback = FakeRouter(
        LLMResponse(
            tool_calls=[ToolCallSpec(id="2", name="create_task", arguments={"title": "mua sữa"})]
        ),
        LLMResponse(
            tool_calls=[ToolCallSpec(id="3", name="create_task", arguments='{"title":"mua sữa"}')]
        ),
    )
    router = TaskSpecialistRouter(base, FakeRouter(), fallback)
    message = [{"role": "user", "content": "Tạo task mua sữa"}]
    tools = [{"type": "function"}]
    assert (await router.complete(message, tools)).tool_calls[0].id == "2"
    assert (await router.complete(message, tools)).tool_calls[0].id == "3"
    assert (await router.complete(message, tools)).content == "Bạn muốn tạo việc gì?"
    assert len(fallback.calls) == 2


async def test_task_specialist_does_not_replace_call_with_different_tool():
    primary = ToolCallSpec(id="1", name="create_task", arguments={"title": "đổi tên"})
    alternate = ToolCallSpec(id="2", name="search_tasks", arguments={"query": "mua sữa"})
    router = TaskSpecialistRouter(
        FakeRouter(LLMResponse(tool_calls=[primary])),
        FakeRouter(),
        FakeRouter(LLMResponse(tool_calls=[alternate])),
    )
    response = await router.complete(
        [{"role": "user", "content": "Tạo task mua sữa"}], [{"type": "function"}]
    )
    assert response.tool_calls == [primary]


async def test_chat_is_answered_by_dialogue_model_without_tools():
    dialogue = FakeRouter(LLMResponse(content="CHAT"), LLMResponse(content="Xin chào"))
    tool_model = FakeRouter()
    result = await SpecialistRouter(dialogue, tool_model).complete(
        [{"role": "user", "content": "Xin chào"}], [{"tool": "example"}]
    )
    assert result.content == "Xin chào"
    assert dialogue.calls[1][1] == []
    assert not tool_model.calls


@pytest.mark.parametrize(
    "message",
    [
        "Tóm tắt các công việc hiện có của tôi.",
        "Tôi còn những việc nào chưa xong?",
        "Liệt kê task của mình",
        "Xem danh sách việc chưa hoàn thành",
    ],
)
async def test_personal_task_reads_bypass_chat_classifier(message):
    dialogue = FakeRouter()
    tools = FakeRouter(LLMResponse(content="tool"))
    router = SpecialistRouter(dialogue, tools)
    result = await router.complete([{"role": "user", "content": message}], [{"tool": "example"}])
    assert personal_task_read(message)
    assert result.content == "tool" and not dialogue.calls
    assert router.decisions == ["TOOL"]


def test_general_task_help_is_not_forced_to_tool_specialist():
    assert not personal_task_read("Hướng dẫn ngắn gọn cách thêm một công việc.")


async def test_unknown_route_and_classifier_error_default_to_tool_model():
    for reply in (LLMResponse(content="unclear"), RuntimeError("unavailable")):
        dialogue = FakeRouter(reply)
        tool_model = FakeRouter(LLMResponse(content="tool model"))
        result = await SpecialistRouter(dialogue, tool_model).complete(
            [{"role": "user", "content": "Thêm task"}], [{"tool": "example"}]
        )
        assert result.content == "tool model"


async def test_tool_result_stays_with_specialist():
    dialogue = FakeRouter()
    tool_model = FakeRouter(LLMResponse(content="done"))
    messages = [{"role": "user", "content": "Tạo task"}, {"role": "tool", "content": "{}"}]
    await SpecialistRouter(dialogue, tool_model).complete(messages, [{"tool": "example"}])
    assert len(tool_model.calls) == 1
    assert not dialogue.calls


async def test_tool_first_does_not_rewrite_calls_or_tool_results():
    dialogue = FakeRouter()
    tool_model = FakeRouter(
        LLMResponse(tool_calls=[ToolCallSpec(id="1", name="create_task", arguments={})]),
        LLMResponse(content="Chờ duyệt"),
    )
    router = ToolFirstRouter(dialogue, tool_model)
    first = await router.complete([{"role": "user", "content": "Tạo task"}], [{"tool": "x"}])
    result = await router.complete(
        [{"role": "user", "content": "Tạo task"}, {"role": "tool", "content": "pending"}],
        [{"tool": "x"}],
    )
    assert first.tool_calls[0].name == "create_task"
    assert result.content == "Chờ duyệt"
    assert not dialogue.calls


async def test_tool_first_uses_original_when_dialogue_unavailable():
    dialogue = FakeRouter(RuntimeError("unavailable"))
    tool_model = FakeRouter(LLMResponse(content="Bạn muốn làm gì?"))
    result = await ToolFirstRouter(dialogue, tool_model).complete(
        [{"role": "user", "content": "Xin chào"}], [{"tool": "x"}]
    )
    assert result.content == "Bạn muốn làm gì?"
