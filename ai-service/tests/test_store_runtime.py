from __future__ import annotations

from datetime import date
from unittest.mock import AsyncMock

import pytest

from app.config import Settings
from app.main import create_app
from app.store.memory import InMemoryStore
from app.store.postgres import PostgresStore
from tests.fake_llm import FakeLLM


async def test_lifespan_uses_configured_postgres_and_closes_pool(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    pool = AsyncMock()
    create_pool = AsyncMock(return_value=pool)
    monkeypatch.setattr("app.main.asyncpg.create_pool", create_pool)
    app = create_app(
        settings=Settings(supabase_db_url="postgresql://example"), llm_client=FakeLLM()
    )
    async with app.router.lifespan_context(app):
        assert isinstance(app.state.store, PostgresStore)
    create_pool.assert_awaited_once_with(dsn="postgresql://example")
    pool.close.assert_awaited_once()


async def test_lifespan_uses_memory_without_database_url() -> None:
    app = create_app(settings=Settings(supabase_db_url=""), llm_client=FakeLLM())
    async with app.router.lifespan_context(app):
        assert type(app.state.store) is InMemoryStore


async def test_postgres_quota_passes_date_object_to_asyncpg() -> None:
    pool = AsyncMock()
    pool.fetchrow.return_value = {"messages": 1}
    allowed, count = await PostgresStore(pool).check_and_increment_quota("u", "2026-11-29", 60)
    assert (allowed, count) == (True, 1)
    assert pool.fetchrow.await_args.args[2] == date(2026, 11, 29)
