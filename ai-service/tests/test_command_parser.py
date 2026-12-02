from __future__ import annotations

from datetime import datetime

import httpx
import pytest

from app.agent.command_parser import parse_command, parse_plan
from app.agent.prompt import VN_TZ
from app.config import Settings
from app.llm.router import LLMResponse
from app.main import create_app
from tests.fake_be import create_fake_be_app
from tests.fake_llm import FakeLLM
from tests.test_phase1 import _parse_sse_frames

NOW = datetime(2033, 3, 7, 6, 10, tzinfo=VN_TZ)  # a Monday


def at(day: int, hour: int, minute: int = 0) -> str:
    return datetime(2033, 3, day, hour, minute, tzinfo=VN_TZ).isoformat()


@pytest.mark.parametrize(
    ("message", "args"),
    [
        ("Thêm việc nộp đơn", {"title": "nộp đơn"}),
        ("Thêm việc nộp đơn ưu tiên cao", {"title": "nộp đơn", "priority": 1}),
        ("Tạo task nộp đơn mức ưu tiên 2", {"title": "nộp đơn", "priority": 2}),
        (
            "Thêm task nộp đơn ngày mai, ưu tiên thấp nhất",
            {"title": "nộp đơn", "deadline": at(8, 23, 59), "priority": 4},
        ),
        ("Thêm việc nộp đơn hạn 17h thứ sáu", {"title": "nộp đơn", "deadline": at(11, 17)}),
        ("Thêm việc nộp đơn hạn 9/3", {"title": "nộp đơn", "deadline": at(9, 23, 59)}),
        ("Thêm việc nộp đơn, ước tính 45 phút", {"title": "nộp đơn", "estimateMin": 45}),
        ("Tạo task nộp đơn mất khoảng 2 tiếng", {"title": "nộp đơn", "estimateMin": 120}),
        ("Bạn tạo giúp tôi một task nộp đơn nha", {"title": "nộp đơn"}),
        ("Thêm việc dọn ngăn tủ thứ ba", {"title": "dọn ngăn tủ thứ ba"}),
        ("Thêm việc mua rau và thịt", {"title": "mua rau và thịt"}),
        ("Thêm việc nộp đơn thứ 6", {"title": "nộp đơn", "deadline": at(11, 23, 59)}),
        ("Thêm việc nộp đơn cn này", {"title": "nộp đơn", "deadline": at(13, 23, 59)}),
        ("Thêm việc nộp đơn t4 tuần sau", {"title": "nộp đơn", "deadline": at(16, 23, 59)}),
        ("Thêm việc đọc chương thứ 6", {"title": "đọc chương thứ 6"}),
        ("Việc gấp: nộp đơn", {"title": "nộp đơn", "priority": 1}),
    ],
)
def test_parse_task(message: str, args: dict) -> None:
    command = parse_command(message, NOW)
    assert command is not None
    assert (command.tool, command.args) == ("create_task", args)


@pytest.mark.parametrize(
    ("message", "when"),
    [
        ("Nhắc tôi gọi mẹ lúc 14 giờ 30 ngày mai", at(8, 14, 30)),
        ("Nhắc mình gọi mẹ lúc 8 giờ tối nay", at(7, 20)),
        ("Ngày mai nhắc tôi gọi mẹ", at(8, 8)),
        ("9 giờ sáng ngày kia nhắc mình gọi mẹ", at(9, 9)),
        ("Nhắc tôi gọi mẹ chiều thứ sáu", at(11, 15)),
        ("Đặt lời nhắc gọi mẹ 9:15 hôm nay", at(7, 9, 15)),
    ],
)
def test_parse_reminder(message: str, when: str) -> None:
    command = parse_command(message, NOW)
    assert command is not None
    assert command.tool == "create_reminder"
    assert command.args == {"message": "gọi mẹ", "remindAt": when}


@pytest.mark.parametrize(
    "message",
    [
        "Thêm việc giúp mình",
        "Nhắc tôi nhé",
        "Nhắc tôi gọi mẹ",
        "Thêm việc mới nhưng chưa có tên",
        "Thêm việc nộp báo cáo thứ sáu",
        "Thêm việc nộp báo cáo t6",
        "Thêm việc ôn tập cuối tuần",
        "Nhắc tôi gọi mẹ lúc 3 giờ ngày mai",
        "Nhắc tôi gọi mẹ 30 phút nữa",
        "Nhắc tôi ăn sáng ngày mai",
        "Nhắc tôi gọi mẹ lúc 5h sáng nay",
        "Thêm việc đó",
        "Xóa task mã QA-001",
        "Xóa tất cả việc",
        "Đổi ưu tiên task nộp đơn thành 1",
        "Thêm việc nộp đơn được không?",
        "Thêm việc rửa xe và việc đổ rác",
    ],
)
def test_unclear_messages_are_left_to_the_model(message: str) -> None:
    assert parse_plan(message, NOW) is None


@pytest.mark.parametrize(
    ("message", "tools"),
    [
        ("Thêm việc A1 ngày mai rồi nhắc tôi gọi mẹ tối nay", ["create_task", "create_reminder"]),
        ("Thêm 3 việc: rửa xe, đổ rác, giặt áo", ["create_task"] * 3),
        (
            "Tạo task rửa xe; nhắc tôi gọi mẹ ngày kia; tìm việc đổ rác",
            ["create_task", "create_reminder", "search_tasks"],
        ),
    ],
)
def test_parse_several_actions(message: str, tools: list[str]) -> None:
    plan = parse_plan(message, NOW)
    assert plan is not None
    assert [c.tool for c in plan.commands] == tools


def test_too_many_actions() -> None:
    plan = parse_plan("Thêm các việc: a1, b2, c3, d4, e5, f6", NOW)
    assert plan is not None
    assert (plan.too_many, plan.commands) == (6, [])


@pytest.mark.parametrize(
    ("action", "tool"),
    [
        ("đánh dấu hoàn thành", "complete_task"),
        ("đổi ưu tiên sang mức 1", "set_priority"),
        ("đặt nhắc nhở lúc 16h chiều mai", "create_reminder"),
        ("dời hạn sang 16h chiều mai", "update_task"),
        ("xóa nó đi", "delete_task"),
        ("đổi tên thành Nộp hồ sơ", "update_task"),
        ("gắn nhắc nhở gọi lại lúc 15h hôm nay", "create_reminder"),
    ],
)
def test_conditional_plan(action: str, tool: str) -> None:
    plan = parse_plan(f"Tìm task nộp đơn, nếu chỉ có một kết quả thì {action}.", NOW)
    assert plan is not None and plan.if_single is not None
    assert plan.if_single.tool == tool


async def _chat(message: str, *, mode: str = "auto", titles: tuple[str, ...] = (), on: bool = True):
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
    llm = FakeLLM([LLMResponse(content="Model trả lời.", model_target="small")])
    settings = Settings(
        router_mode="small_only",
        small_command_parser=on,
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
    frames = _parse_sse_frames(response.text)
    text = "".join(data.get("delta", "") for event, data in frames if event == "text")
    return frames, state, text


# The application runs on the real clock, so these messages use relative times only.
TWO_STEPS = "Thêm việc rửa xe ngày mai rồi nhắc tôi gọi mẹ ngày mai"


async def test_several_actions_run_in_auto() -> None:
    frames, state, text = await _chat(TWO_STEPS)
    assert len(state.tasks) == 1 and len(state.reminders) == 1
    assert frames[-1][1]["toolCalls"] == 2
    assert "Đã tạo task “rửa xe”" in text


async def test_several_actions_wait_for_approval_in_ask() -> None:
    frames, state, text = await _chat(TWO_STEPS, mode="ask_always")
    assert [e for e, _ in frames].count("pending_action") == 2
    assert not state.tasks and not state.reminders
    assert "chờ bạn duyệt" in text


async def test_too_many_actions_run_nothing() -> None:
    _, state, text = await _chat("Thêm các việc: a1, b2, c3, d4, e5, f6")
    assert not state.tasks
    assert "chưa thực hiện thao tác nào" in text


@pytest.mark.parametrize(
    ("titles", "done"), [(("nộp đơn",), True), (("nộp đơn", "nộp đơn 2"), False)]
)
async def test_conditional_runs_only_for_a_single_result(
    titles: tuple[str, ...], done: bool
) -> None:
    _, state, _ = await _chat(
        "Tìm task nộp đơn, nếu chỉ có một kết quả thì đánh dấu hoàn thành", titles=titles
    )
    assert any(t["status"] == "done" for t in state.tasks.values()) is done


async def test_conditional_delete_still_needs_approval() -> None:
    frames, state, _ = await _chat(
        "Tìm task nộp đơn, nếu chỉ có một kết quả thì xóa nó", titles=("nộp đơn",)
    )
    assert "pending_action" in [e for e, _ in frames]
    assert not any(t.get("deletedAt") for t in state.tasks.values())


async def test_plain_delete_waits_for_approval() -> None:
    frames, state, text = await _chat("Xóa việc nộp đơn", titles=("nộp đơn",))
    assert "pending_action" in [e for e, _ in frames]
    assert "chờ bạn duyệt" in text


async def test_flag_off_or_unclear_message_uses_the_model() -> None:
    for message, on in (("Thêm việc rửa xe", False), ("Rảnh thì rửa xe nhỉ", True)):
        _, state, text = await _chat(message, on=on)
        assert not state.tasks
        assert text == "Model trả lời."
