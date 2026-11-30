from __future__ import annotations

import json
import uuid
from collections.abc import AsyncIterator
from typing import Literal

from fastapi import APIRouter, Header, Query, Request
from sse_starlette.sse import EventSourceResponse

from app.agent.loop import handle_turn
from app.api.chat import _extract_bearer_token, _extract_user_id_from_jwt

router = APIRouter(prefix="/ai/proactive", tags=["ai"])

PROMPTS = {
    "morning_plan": (
        "Kiểm tra các việc chưa hoàn thành và đề xuất tối đa ba việc quan trọng hôm nay. "
        "Nếu không có việc, hãy cho người dùng biết."
    ),
    "overdue": (
        "Kiểm tra các việc quá hạn và đề xuất dời hạn hoặc chia nhỏ nếu phù hợp. "
        "Nếu không có việc quá hạn, hãy cho người dùng biết."
    ),
    "due_soon": (
        "Kiểm tra các việc đến hạn trong 24 giờ và đề xuất việc cần tập trung. "
        "Nếu không có việc sắp đến hạn, hãy cho người dùng biết."
    ),
}


@router.post("/run")
async def run_proactive(
    request: Request,
    trigger: Literal["morning_plan", "overdue", "due_soon"] = Query(),
    authorization: str | None = Header(default=None),
) -> EventSourceResponse:
    jwt = _extract_bearer_token(authorization)
    state = request.app.state

    async def events() -> AsyncIterator[dict[str, str]]:
        async for event in handle_turn(
            user_id=_extract_user_id_from_jwt(jwt),
            jwt=jwt,
            message=PROMPTS[trigger],
            conversation_id=str(uuid.uuid4()),
            settings=state.settings,
            store=state.store,
            router=state.router,
            registry=state.registry,
            be=state.be_client,
            source="proactive",
            count_quota=False,
        ):
            yield {"event": event.event, "data": json.dumps(event.data, ensure_ascii=False)}

    return EventSourceResponse(events())
