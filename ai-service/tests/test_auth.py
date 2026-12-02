from __future__ import annotations

import httpx
import pytest

from app.config import Settings
from app.main import create_app
from tests.fake_llm import FakeLLM


@pytest.mark.parametrize(
    "status,body,expected",
    [
        (200, {"id": "verified-user"}, 200),
        (401, {"message": "invalid token"}, 401),
        (200, {"sub": "forged"}, 503),
        (500, {}, 503),
    ],
)
async def test_auth_uses_verified_identity(status: int, body: dict, expected: int) -> None:
    seen = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(status, json=body)

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as auth_http:
        app = create_app(
            settings=Settings(supabase_url="https://auth.example", supabase_anon_key="public"),
            llm_client=FakeLLM(),
            http_client=auth_http,
        )
        async with app.router.lifespan_context(app):
            async with httpx.AsyncClient(
                transport=httpx.ASGITransport(app=app), base_url="http://test"
            ) as api:
                response = await api.post(
                    "/ai/chat?mock=1",
                    json={"message": "test"},
                    headers={"Authorization": "Bearer forged.or.expired"},
                )
    assert response.status_code == expected
    assert seen[0].url.path == "/auth/v1/user"
    assert seen[0].headers["authorization"] == "Bearer forged.or.expired"


async def test_missing_auth_configuration_fails_closed() -> None:
    app = create_app(settings=Settings(supabase_url="", supabase_anon_key=""), llm_client=FakeLLM())
    async with app.router.lifespan_context(app):
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://test"
        ) as api:
            response = await api.post(
                "/ai/chat?mock=1",
                json={"message": "test"},
                headers={"Authorization": "Bearer anything"},
            )
    assert response.status_code == 503


@pytest.mark.parametrize(
    "path,kwargs",
    [
        ("/ai/documents", {"files": {"file": ("plan.txt", "hello")}}),
        ("/ai/proactive/run?trigger=morning_plan", {}),
        ("/ai/actions/example/approve", {}),
        ("/ai/actions/example/reject", {}),
    ],
)
async def test_other_routes_reject_unverified_tokens(path: str, kwargs: dict) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/auth/v1/user"
        return httpx.Response(401, json={"message": "invalid token"})

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as auth_http:
        app = create_app(
            settings=Settings(supabase_url="https://auth.example", supabase_anon_key="public"),
            llm_client=FakeLLM(),
            http_client=auth_http,
        )
        async with app.router.lifespan_context(app):
            async with httpx.AsyncClient(
                transport=httpx.ASGITransport(app=app), base_url="http://test"
            ) as api:
                response = await api.post(
                    path, headers={"Authorization": "Bearer forged.token.value"}, **kwargs
                )
    assert response.status_code == 401
