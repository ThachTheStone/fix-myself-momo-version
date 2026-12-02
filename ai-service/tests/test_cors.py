from __future__ import annotations

import httpx
import pytest

from app.config import Settings
from app.main import create_app
from tests.fake_llm import FakeLLM


async def test_cors_allows_only_configured_origins() -> None:
    app = create_app(
        settings=Settings(cors_origins="http://localhost:5173", supabase_db_url=""),
        llm_client=FakeLLM(),
    )
    async with app.router.lifespan_context(app):
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://test"
        ) as client:
            headers = {
                "Origin": "http://localhost:5173",
                "Access-Control-Request-Method": "POST",
                "Access-Control-Request-Headers": "authorization,content-type",
            }
            allowed = await client.options("/ai/chat", headers=headers)
            headers["Origin"] = "https://untrusted.example"
            denied = await client.options("/ai/chat", headers=headers)
    assert allowed.status_code == 200
    assert allowed.headers["access-control-allow-origin"] == "http://localhost:5173"
    assert denied.status_code == 400
    assert "access-control-allow-origin" not in denied.headers


@pytest.mark.parametrize("origin", ["*", "null"])
def test_cors_rejects_unsafe_origin(origin: str) -> None:
    with pytest.raises(ValueError):
        create_app(settings=Settings(cors_origins=origin, supabase_db_url=""))
