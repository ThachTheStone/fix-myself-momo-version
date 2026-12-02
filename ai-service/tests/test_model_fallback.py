import asyncio

import httpx
import pytest

from app.agent.loop import handle_turn
from app.config import Settings
from app.llm.health import check_endpoints
from app.llm.router import LLMResponse, ModelRouter, RouterError, SmallHealthState
from app.main import create_app
from app.store.memory import InMemoryStore
from app.tools.be_client import BEClient
from app.tools.server_tools import build_p0_registry
from tests.fake_be import create_fake_be_app
from tests.fake_llm import FakeLLM


async def verify_test_token(token: str) -> str:
    return "test-user"


async def test_cloud_failure_falls_back_to_local() -> None:
    client = FakeLLM(
        responses=[RuntimeError("cloud"), RuntimeError("backup"), LLMResponse(content="ok")]
    )
    router = ModelRouter(Settings(router_mode="cloud_only"), client=client)

    response = await router.complete([], [])

    assert response.content == "ok"
    assert [call["target"] for call in client.calls] == ["cloud", "cloud_backup", "small"]


async def test_cloud_mode_reports_local_fallback_health() -> None:
    transport = httpx.MockTransport(lambda request: httpx.Response(200, json={"data": []}))
    async with httpx.AsyncClient(transport=transport) as client:
        status = await check_endpoints(
            client, Settings(router_mode="cloud_only"), SmallHealthState()
        )
    assert status["small"] == "up"


async def test_local_timeout_is_retried() -> None:
    client = FakeLLM(responses=[TimeoutError("timeout"), LLMResponse(content="ok")])
    router = ModelRouter(Settings(router_mode="small_only"), client=client)

    response = await router.complete([], [])

    assert response.content == "ok"
    assert len(client.calls) == 2


async def test_local_requests_wait_for_available_slot() -> None:
    class SlowClient:
        def __init__(self) -> None:
            self.active = 0
            self.maximum = 0

        async def complete(self, messages, tools, *, target, timeout_s, max_tokens):
            self.active += 1
            self.maximum = max(self.maximum, self.active)
            await asyncio.sleep(0.05)
            self.active -= 1
            return LLMResponse(content="ok")

    client = SlowClient()
    router = ModelRouter(
        Settings(router_mode="small_only", small_queue_timeout_s=1, small_max_concurrency=1),
        client=client,
    )
    results = await asyncio.gather(router.complete([], []), router.complete([], []))

    assert len(results) == 2
    assert client.maximum == 1


async def test_ten_requests_queue_when_clouds_fail() -> None:
    class Client:
        def __init__(self) -> None:
            self.active = 0
            self.maximum = 0

        async def complete(self, messages, tools, *, target, timeout_s, max_tokens):
            if target != "small":
                raise RuntimeError("unavailable")
            self.active += 1
            self.maximum = max(self.maximum, self.active)
            await asyncio.sleep(0.02)
            self.active -= 1
            return LLMResponse(content="ok", model_target=target)

    client = Client()
    settings = Settings(router_mode="hybrid", small_queue_timeout_s=2, small_max_concurrency=1)
    router = ModelRouter(settings, client=client)
    results = await asyncio.gather(*(router.complete([], []) for _ in range(10)))
    assert len(results) == 10
    assert client.maximum == 1


async def test_all_models_failing_returns_model_unavailable() -> None:
    client = FakeLLM(
        responses=[RuntimeError("cloud"), RuntimeError("backup"), RuntimeError("local")]
    )
    router = ModelRouter(Settings(router_mode="cloud_only"), client=client)
    with pytest.raises(RouterError) as error:
        await router.complete([], [])
    assert error.value.code == "MODEL_UNAVAILABLE"


async def test_greeting_uses_no_model_or_backend() -> None:
    client = FakeLLM()
    app = create_app(settings=Settings(daily_message_limit=1), llm_client=client)
    async with app.router.lifespan_context(app):
        app.state.identity_verifier = verify_test_token
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://testserver"
        ) as api:
            response = await api.post(
                "/ai/chat",
                json={"message": "Chào!"},
                headers={"Authorization": "Bearer test"},
            )
    assert response.status_code == 200
    assert "Chào bạn" in response.text
    assert not client.calls


async def test_done_uses_response_model_for_its_own_turn() -> None:
    class Router:
        last_target = "cloud"

        async def complete(self, *args, **kwargs):
            return LLMResponse(content="Xong", model_target="small")

    be_app, _ = create_fake_be_app()
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=be_app)) as client:
        events = [
            event
            async for event in handle_turn(
                user_id="user",
                jwt="token",
                message="giúp tôi",
                conversation_id="conversation",
                settings=Settings(),
                store=InMemoryStore(),
                router=Router(),
                registry=build_p0_registry(),
                be=BEClient(client, base_url="http://fake-be"),
            )
        ]
    assert events[-1].data["model"] == "small"
