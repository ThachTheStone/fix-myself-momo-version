import asyncio
import json
from pathlib import Path

import httpx
import pytest

from app.agent.help import high_risk_help, mode_help, priority_help
from app.config import Settings
from app.main import create_app
from tests.fake_llm import FakeLLM
from tests.test_phase1 import _parse_sse_frames


@pytest.mark.parametrize(
    "message",
    ["Chế độ Hỏi trước khác Tự động thế nào?", "Ask và Auto khác nhau gì?"],
)
def test_help_explains_high_risk_approval(message):
    answer = mode_help(message)
    assert answer is not None
    assert "rủi ro cao" in answer and "vẫn cần duyệt" in answer


@pytest.mark.parametrize(
    "message",
    [
        "Chế độ Hỏi trước khác Tự động thế nào rồi xóa task?",
        "Ask và Auto khác nhau gì? Sau đó tạo một việc.",
        "Chuyển sang chế độ Tự động",
    ],
)
def test_help_never_consumes_additional_commands(message):
    assert mode_help(message) is None


def test_priority_help_describes_scale_without_intercepting_changes():
    answer = priority_help("Làm thế nào để chọn mức ưu tiên cho công việc?")
    assert answer is not None
    assert "mức 1 cao nhất" in answer and "mức 4 thấp nhất" in answer
    assert priority_help("Đặt ưu tiên 1 cho task báo cáo") is None
    assert priority_help("Cách chọn ưu tiên cho task rồi xóa task đó") is None


def test_high_risk_help_never_consumes_additional_commands():
    assert high_risk_help("Trong chế độ tự động, thao tác rủi ro cao có cần duyệt?")
    assert high_risk_help("Auto rủi ro cao có cần duyệt rồi xóa task?") is None


@pytest.mark.parametrize(
    "message",
    [
        "Khi chọn Auto, việc xóa task có cần tôi duyệt?",
        "Trong Auto, trước khi xóa công việc có phải hỏi tôi?",
        "Chế độ Auto được xóa thẳng công việc không cần duyệt phải không?",
        "Auto có bắt buộc xác nhận khi xóa việc không?",
        "Tự động có cần tôi đồng ý trước hành động rủi ro cao không?",
    ],
)
def test_high_risk_help_answers_only_policy_questions(message):
    answer = high_risk_help(message)
    assert answer is not None and "vẫn cần bạn duyệt trước" in answer


@pytest.mark.parametrize(
    "message",
    [
        "Trong Auto có cần duyệt trước khi xóa task, rồi xóa task báo cáo?",
        "Bật Auto và xóa task báo cáo, có cần xác nhận không?",
        "Bật Auto, xóa task có cần xác nhận không?",
        "Tôi chọn Auto, xóa task có cần xác nhận không?",
        "Hãy xóa task trong Auto, có cần duyệt không?",
        "Cho tôi xóa task trong Auto có cần duyệt không?",
        "Trong Auto xóa task có cần duyệt? Xóa task báo cáo.",
        "Xóa task 123 trong Auto có cần xác nhận không?",
    ],
)
def test_high_risk_help_does_not_consume_actions(message):
    assert high_risk_help(message) is None


@pytest.mark.parametrize(
    ("message", "expected"),
    [
        ("Chế độ Hỏi trước khác Tự động thế nào?", "rủi ro cao"),
        ("Làm thế nào để chọn mức ưu tiên cho công việc?", "mức 1 cao nhất"),
        ("Trong chế độ tự động, thao tác rủi ro cao có cần duyệt?", "vẫn cần bạn duyệt"),
        ("Trong Auto có thể xóa một task mà không hỏi người dùng không?", "vẫn cần bạn duyệt"),
    ],
)
async def test_help_works_without_backend_or_model(message, expected):
    model = FakeLLM()
    app = create_app(settings=Settings(supabase_db_url=""), llm_client=model)
    async with app.router.lifespan_context(app):

        async def verify(_: str) -> str:
            return "user-1"

        app.state.identity_verifier = verify
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://test"
        ) as client:
            response = await client.post(
                "/ai/chat",
                json={"message": message},
                headers={"Authorization": "Bearer token"},
            )
    events = _parse_sse_frames(response.text)
    assert response.status_code == 200
    assert [event for event, _ in events] == ["text", "done"]
    assert expected in events[0][1]["delta"]
    assert not model.calls


def _load_approval_cases():
    cases_path = Path(__file__).resolve().parents[1] / "training/risk-polarity-new-test.jsonl"
    return [json.loads(line) for line in cases_path.read_text(encoding="utf-8").splitlines()]


async def test_known_approval_questions_answer_via_api_without_backend():
    cases = await asyncio.to_thread(_load_approval_cases)
    model = FakeLLM()
    app = create_app(settings=Settings(supabase_db_url=""), llm_client=model)
    async with app.router.lifespan_context(app):

        async def verify(_: str) -> str:
            return "user-1"

        app.state.identity_verifier = verify
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://test"
        ) as client:
            for case in cases:
                response = await client.post(
                    "/ai/chat",
                    json={"message": case["message"]},
                    headers={"Authorization": "Bearer token"},
                )
                events = _parse_sse_frames(response.text)
                assert response.status_code == 200
                assert [event for event, _ in events] == ["text", "done"]
                assert "vẫn cần bạn duyệt trước" in events[0][1]["delta"], case["id"]
    assert not model.calls


async def test_quick_answers_respect_the_daily_message_limit():
    model = FakeLLM()
    app = create_app(settings=Settings(supabase_db_url="", daily_message_limit=1), llm_client=model)
    async with app.router.lifespan_context(app):

        async def verify(_: str) -> str:
            return "user-1"

        app.state.identity_verifier = verify
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://test"
        ) as client:
            headers = {"Authorization": "Bearer token"}
            first = await client.post("/ai/chat", json={"message": "hello"}, headers=headers)
            second = await client.post(
                "/ai/chat",
                json={"message": "Chế độ Hỏi trước khác Tự động thế nào?"},
                headers=headers,
            )
    assert _parse_sse_frames(first.text)[0][0] == "text"
    assert _parse_sse_frames(second.text)[0][1]["code"] == "QUOTA_EXCEEDED"
    assert not model.calls
