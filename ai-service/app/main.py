from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager, suppress

import asyncpg
import httpx
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.actions import router as actions_router
from app.api.chat import router as chat_router
from app.api.documents import router as documents_router
from app.api.health import router as health_router
from app.api.proactive import router as proactive_router
from app.config import Settings, get_settings
from app.llm.health import monitor_small_model
from app.llm.router import LLMClientProtocol, ModelRouter
from app.store.memory import InMemoryStore
from app.store.postgres import PostgresStore
from app.tools.be_client import BEClient
from app.tools.server_tools import build_p0_registry


def create_app(
    *,
    settings: Settings | None = None,
    llm_client: LLMClientProtocol | None = None,
    http_client: httpx.AsyncClient | None = None,
) -> FastAPI:
    """Khởi tạo FastAPI app cho AI service (QĐ-HARNESS-002)."""
    resolved_settings = settings or get_settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        owns_client = http_client is None
        client = http_client or httpx.AsyncClient()
        app.state.settings = resolved_settings
        app.state.http_client = client
        pool = None
        if resolved_settings.supabase_db_url:
            pool = await asyncpg.create_pool(dsn=resolved_settings.supabase_db_url)
            app.state.store = PostgresStore(pool)
        else:
            app.state.store = InMemoryStore()
        app.state.registry = build_p0_registry()
        app.state.router = ModelRouter(resolved_settings, client=llm_client)
        app.state.be_client = BEClient(
            client,
            base_url=resolved_settings.be_base_url,
            timeout_s=resolved_settings.be_timeout_s,
        )
        health_task = asyncio.create_task(
            monitor_small_model(client, resolved_settings, app.state.router.health)
        )
        try:
            yield
        finally:
            health_task.cancel()
            with suppress(asyncio.CancelledError):
                await health_task
            if pool is not None:
                await pool.close()
            if owns_client:
                await client.aclose()

    app = FastAPI(title="Fix Myself AI Service", version="0.1.0", lifespan=lifespan)
    origins = [
        origin.strip() for origin in resolved_settings.cors_origins.split(",") if origin.strip()
    ]
    if "*" in origins or "null" in origins:
        raise ValueError("CORS origins must explicitly identify trusted applications")
    if origins:
        app.add_middleware(
            CORSMiddleware,
            allow_origins=origins,
            allow_methods=["POST"],
            allow_headers=["Authorization", "Content-Type"],
        )
    app.include_router(chat_router)
    app.include_router(documents_router)
    app.include_router(actions_router)
    app.include_router(health_router)
    app.include_router(proactive_router)
    return app


app = create_app()
