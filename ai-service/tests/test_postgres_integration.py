from __future__ import annotations

import os
import uuid
from datetime import UTC, datetime, timedelta

import pytest

from app.config import Settings
from app.main import create_app
from app.store.memory import PendingActionRecord
from tests.fake_llm import FakeLLM

DB_URL = os.getenv("FIX_MYSELF_TEST_DB_URL")
pytestmark = pytest.mark.skipif(not DB_URL, reason="cần Postgres test đã áp migration")


async def test_persistence_across_app_restart() -> None:
    user = str(uuid.uuid4())
    now = datetime.now(UTC)
    settings = Settings(supabase_db_url=DB_URL or "")
    app = create_app(settings=settings, llm_client=FakeLLM())
    async with app.router.lifespan_context(app):
        store = app.state.store
        assert await store.check_and_increment_quota(user, "2026-11-29", 1) == (True, 1)
        await store.append_turn_messages(
            user, "conversation", "turn", [{"role": "user", "content": "hello"}]
        )
        await store.update_conversation_summary(user, "conversation", "summary")
        await store.save_last_write_turn(user, "conversation", "turn")
        await store.save_pending_action(
            PendingActionRecord(
                id=str(uuid.uuid4()),
                user_id=user,
                turn_id="turn",
                tool="delete_task",
                args={"taskId": "task"},
                risk="high",
                source="chat",
                preview={},
                status="pending",
                expires_at=now + timedelta(minutes=30),
                created_at=now,
                conversation_id="conversation",
            )
        )
        action_id = await store._pool.fetchval(
            "SELECT id FROM ai.pending_action WHERE user_id=$1", user
        )
    async with app.router.lifespan_context(app):
        store = app.state.store
        assert await store.check_and_increment_quota(user, "2026-11-29", 1) == (False, 1)
        summary, messages = await store.get_context(user, "conversation")
        assert summary == "summary"
        assert messages == [{"role": "user", "content": "hello"}]
        assert await store.read_last_write_turn(user, "conversation") == "turn"
        pending = await store.get_pending_action(action_id, user)
        assert pending and pending.conversation_id == "conversation"
        status, _ = await store.transition_pending_status(action_id, user, "approved", now)
        assert status == "OK"
        status, _ = await store.transition_pending_status(action_id, user, "approved", now)
        assert status == "NOT_FOUND"
