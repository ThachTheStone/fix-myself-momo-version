import httpx
import pytest

from app.agent.help import mode_help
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


async def test_mode_help_works_without_backend_or_model():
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
                json={"message": "Chế độ Hỏi trước khác Tự động thế nào?"},
                headers={"Authorization": "Bearer token"},
            )
    events = _parse_sse_frames(response.text)
    assert response.status_code == 200
    assert [event for event, _ in events] == ["text", "done"]
    assert "rủi ro cao" in events[0][1]["delta"]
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
