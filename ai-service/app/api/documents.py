from __future__ import annotations

import asyncio
import json
import uuid
from collections.abc import AsyncIterator
from datetime import datetime
from zoneinfo import ZoneInfo

from fastapi import APIRouter, File, Header, HTTPException, Request, UploadFile
from sse_starlette.sse import EventSourceResponse

from app.agent.loop import run_tool
from app.api.auth import authenticate
from app.docs.extract import MAX_DOCUMENT_BYTES, DocumentError, extract_document
from app.docs.planner import PlannerError, plan_document
from app.llm.router import RouterError
from app.tools.registry import ToolContext

router = APIRouter(prefix="/ai", tags=["ai"])
VN_TZ = ZoneInfo("Asia/Ho_Chi_Minh")


@router.post("/documents")
async def upload_document(
    request: Request,
    file: UploadFile = File(),
    authorization: str | None = Header(default=None),
) -> EventSourceResponse:
    jwt, user_id = await authenticate(request, authorization)
    try:
        content = await file.read(MAX_DOCUMENT_BYTES + 1)
    finally:
        await file.close()
    try:
        document = await asyncio.to_thread(extract_document, file.filename or "", content)
    except DocumentError as exc:
        raise HTTPException(
            status_code=exc.status_code, detail={"code": exc.code, "message": str(exc)}
        ) from exc

    turn_id = str(uuid.uuid4())
    state = request.app.state

    async def events() -> AsyncIterator[dict[str, str]]:
        if document.truncated:
            yield {
                "event": "text",
                "data": json.dumps(
                    {"delta": "Chỉ đọc 30.000 ký tự đầu của tài liệu. "}, ensure_ascii=False
                ),
            }
        try:
            plan = await plan_document(state.router, document.text)
            result = await run_tool(
                registry=state.registry,
                store=state.store,
                settings=state.settings,
                tool_name="create_task_tree",
                raw_args=plan.model_dump(mode="json", exclude_none=True),
                ctx=ToolContext(user_id=user_id, jwt=jwt, turn_id=turn_id, be=state.be_client),
                mode="ask_always",
                source="document",
                now=datetime.now(VN_TZ),
            )
            if result.schema_error:
                raise PlannerError("Không tạo được cây công việc hợp lệ.")
            yield {
                "event": "text",
                "data": json.dumps(
                    {"delta": "Đã chuẩn bị cây công việc để bạn xem và duyệt."}, ensure_ascii=False
                ),
            }
            for event in result.events:
                yield {"event": event.event, "data": json.dumps(event.data, ensure_ascii=False)}
        except (PlannerError, RouterError) as exc:
            code = exc.code if isinstance(exc, RouterError) else "DOCUMENT_PLANNING_FAILED"
            message = exc.message if isinstance(exc, RouterError) else str(exc)
            yield {
                "event": "error",
                "data": json.dumps({"code": code, "message": message}, ensure_ascii=False),
            }
        yield {
            "event": "done",
            "data": json.dumps({"turnId": turn_id, "model": "cloud", "toolCalls": 0}),
        }

    return EventSourceResponse(events())
