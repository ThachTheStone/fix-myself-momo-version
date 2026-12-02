import httpx

from app.config import Settings
from app.llm.router import LLMResponse, ToolCallSpec
from app.main import create_app
from tests.fake_be import create_fake_be_app
from tests.fake_llm import FakeLLM


async def verify_test_token(token: str) -> str:
    return "test-user"


async def test_demo_requires_auth_and_valid_trigger() -> None:
    app = create_app(settings=Settings(), llm_client=FakeLLM())
    async with app.router.lifespan_context(app):
        app.state.identity_verifier = verify_test_token
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://test"
        ) as api:
            assert (await api.post("/ai/proactive/run?trigger=morning_plan")).status_code == 401
            response = await api.post(
                "/ai/proactive/run?trigger=unknown", headers={"Authorization": "Bearer test"}
            )
            assert response.status_code == 422


async def test_demo_write_requires_approval() -> None:
    be_app, state = create_fake_be_app()
    model = FakeLLM(
        responses=[
            LLMResponse(
                tool_calls=[
                    ToolCallSpec(id="call", name="create_task", arguments={"title": "Việc gợi ý"})
                ]
            ),
            LLMResponse(content="Đang chờ duyệt"),
        ]
    )
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=be_app)) as be_client:
        app = create_app(settings=Settings(), llm_client=model, http_client=be_client)
        async with app.router.lifespan_context(app):
            app.state.identity_verifier = verify_test_token
            async with httpx.AsyncClient(
                transport=httpx.ASGITransport(app=app), base_url="http://test"
            ) as api:
                response = await api.post(
                    "/ai/proactive/run?trigger=morning_plan",
                    headers={"Authorization": "Bearer test"},
                )
    assert response.status_code == 200
    assert "event: pending_action" in response.text
    assert not state.tasks


async def test_voice_text_uses_normal_chat_path() -> None:
    be_app, _ = create_fake_be_app()
    model = FakeLLM(responses=[LLMResponse(content="Đã nhận lời nói")])
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=be_app)) as be_client:
        app = create_app(settings=Settings(), llm_client=model, http_client=be_client)
        async with app.router.lifespan_context(app):
            app.state.identity_verifier = verify_test_token
            async with httpx.AsyncClient(
                transport=httpx.ASGITransport(app=app), base_url="http://test"
            ) as api:
                response = await api.post(
                    "/ai/chat",
                    json={"message": "Lời nói đã nhận dạng", "inputMode": "voice"},
                    headers={"Authorization": "Bearer test"},
                )
    assert response.status_code == 200
    assert "Đã nhận lời nói" in response.text
    assert model.calls[0]["messages"][-1]["content"] == "Lời nói đã nhận dạng"
