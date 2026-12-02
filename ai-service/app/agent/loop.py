from __future__ import annotations

import json
import time
import uuid
from collections.abc import AsyncIterator
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

from pydantic import BaseModel, ValidationError

from app.agent.arg_repair import repair_tool_args
from app.agent.command_parser import (
    MULTI_STEP_GUIDE,
    Plan,
    describe,
    parse_plan,
    split_actions,
    too_many_guide,
)
from app.agent.context import build_messages, summarize_older_turns
from app.agent.delete_intent import delete_target
from app.agent.help import high_risk_help, mode_help, priority_help
from app.agent.prompt import build_system_prompt
from app.agent.search_intent import search_target
from app.config import Settings
from app.llm.router import ModelRouter, RouterError, TaskKind
from app.policy import permission
from app.policy.pending import build_action_preview
from app.policy.permission import Mode, Source
from app.store.memory import InMemoryStore, PendingActionRecord
from app.tools.be_client import BEClient, BEError, BEResponse, format_model_data
from app.tools.client_tools import build_client_action
from app.tools.registry import Tool, ToolContext, ToolRegistry

VN_TZ = ZoneInfo("Asia/Ho_Chi_Minh")


@dataclass
class SSEEvent:
    """Sự kiện SSE chuẩn hoá (QĐ-HARNESS-010)."""

    event: str
    data: dict[str, Any]


@dataclass
class ToolExecutionResult:
    """Kết quả sau khi chạy một tool qua run_tool()."""

    for_model: str
    events: list[SSEEvent] = field(default_factory=list)
    schema_error: bool = False
    executed_ok: bool = False
    summary_line: str = ""


def _parse_raw_arguments(raw_args: str | dict[str, Any]) -> dict[str, Any]:
    """Giải mã tham số tool call từ string JSON hoặc dict."""
    if isinstance(raw_args, dict):
        return raw_args
    if not raw_args or not raw_args.strip():
        return {}
    parsed = json.loads(raw_args)
    if not isinstance(parsed, dict):
        raise ValueError("Tham số tool phải là JSON object")
    return parsed


async def _execute_tool_and_build_events(
    tool: Tool,
    validated_args: BaseModel,
    ctx: ToolContext,
) -> tuple[list[SSEEvent], str, BEResponse]:
    """Chạy tool.call và đóng gói SSE tool_done (+ client_action nếu có)."""
    be_res = await tool.call(validated_args, ctx)
    summary = tool.summarize(be_res)
    event_data: dict[str, Any] = {
        "turnId": ctx.turn_id,
        "tool": tool.name,
        "summary": summary,
        "undoable": tool.risk != "read"
        and tool.name != "undo_last_action"
        and be_res.action_id is not None,
    }
    if be_res.action_id is not None:
        event_data["actionId"] = be_res.action_id

    events: list[SSEEvent] = [SSEEvent(event="tool_done", data=event_data)]
    if tool.runs_on == "server_client":
        client_payload = build_client_action(tool.name, be_res.data)
        if client_payload is not None:
            events.append(SSEEvent(event="client_action", data=client_payload))
    return events, summary, be_res


async def run_tool(
    *,
    registry: ToolRegistry,
    store: InMemoryStore,
    settings: Settings,
    tool_name: str,
    raw_args: str | dict[str, Any],
    ctx: ToolContext,
    mode: Mode,
    source: Source,
    now: datetime,
    approved: bool = False,
) -> ToolExecutionResult:
    """Đường duy nhất thực thi tool: schema -> permission.check -> BE/pending ([INV-HARNESS-01])."""
    tool = registry.get(tool_name)
    if tool is None:
        return ToolExecutionResult(
            for_model=json.dumps(
                {"error": "UNKNOWN_TOOL", "message": f"Không tồn tại tool '{tool_name}'"},
                ensure_ascii=False,
            ),
            schema_error=True,
        )

    try:
        args_dict = _parse_raw_arguments(raw_args)
        validated_args = tool.args_model.model_validate(args_dict, context={"now": now})
    except (ValueError, ValidationError) as exc:
        return ToolExecutionResult(
            for_model=json.dumps(
                {"error": "TOOL_ARGS_INVALID", "message": str(exc)},
                ensure_ascii=False,
            ),
            schema_error=True,
        )

    decision = permission.check(tool, mode, source)
    if decision == "ask" and not approved:
        action_uuid = str(uuid.uuid4())
        dumped_args = validated_args.model_dump(mode="json", by_alias=True, exclude_none=True)
        expires_at = now + timedelta(minutes=settings.pending_ttl_min)
        task_snapshot: dict[str, Any] | None = None
        if tool.name == "delete_task" and dumped_args.get("taskId"):
            try:
                snap_res = await ctx.be.get(
                    f"/api/tasks/{dumped_args['taskId']}",
                    jwt=ctx.jwt,
                    turn_id=ctx.turn_id,
                    params={"includeChildren": "true"},
                )
                if isinstance(snap_res.data, dict):
                    task_snapshot = snap_res.data
            except BEError:
                task_snapshot = None

        preview = build_action_preview(
            tool.name,
            dumped_args,
            f"Chạy {tool.name}",
            task_snapshot=task_snapshot,
        )
        record = PendingActionRecord(
            id=action_uuid,
            user_id=ctx.user_id,
            turn_id=ctx.turn_id,
            tool=tool.name,
            args=dumped_args,
            risk=tool.risk,
            source=source,
            preview=preview,
            status="pending",
            expires_at=expires_at,
            created_at=now,
            conversation_id=ctx.conversation_id,
        )
        await store.save_pending_action(record)
        pending_payload: dict[str, Any] = {
            "id": action_uuid,
            "tool": tool.name,
            "risk": tool.risk,
            "title": (
                "Xác nhận phiên tập trung"
                if tool.name == "start_focus_session"
                else f"Xác nhận {tool.name}"
            ),
            "preview": preview,
            "expiresAt": expires_at.isoformat(),
        }
        return ToolExecutionResult(
            for_model=json.dumps(
                {
                    "status": "pending_approval",
                    "pendingActionId": action_uuid,
                    "message": "Thao tác đang chờ người dùng duyệt.",
                },
                ensure_ascii=False,
            ),
            events=[SSEEvent(event="pending_action", data=pending_payload)],
            executed_ok=True,
            summary_line=f"Đang chờ duyệt {tool.name}",
        )

    events, summary, be_res = await _execute_tool_and_build_events(tool, validated_args, ctx)
    return ToolExecutionResult(
        for_model=format_model_data(be_res.data),
        events=events,
        executed_ok=True,
        summary_line=summary,
    )


def _is_delete_without_id(name: str, raw_args: str | dict[str, Any]) -> bool:
    """A `delete_task` call that names no task: the model skipped the search."""
    if name != "delete_task":
        return False
    try:
        return not _parse_raw_arguments(raw_args).get("taskId")
    except ValueError:
        return True


async def _fallback_call(
    name: str,
    args: dict[str, Any],
    *,
    registry: ToolRegistry,
    store: InMemoryStore,
    settings: Settings,
    ctx: ToolContext,
    mode: Mode,
    now: datetime,
    turn_messages: list[dict[str, Any]],
) -> ToolExecutionResult:
    """Run a tool chosen by code (through `run_tool`) and record it in the turn history."""
    call_id = f"fallback-{uuid.uuid4()}"
    result = await run_tool(
        registry=registry,
        store=store,
        settings=settings,
        tool_name=name,
        raw_args=args,
        ctx=ctx,
        mode=mode,
        source="chat",
        now=now,
    )
    function = {"name": name, "arguments": json.dumps(args, ensure_ascii=False)}
    turn_messages.append(
        {
            "role": "assistant",
            "content": None,
            "tool_calls": [{"id": call_id, "type": "function", "function": function}],
        }
    )
    turn_messages.append(
        {"role": "tool", "tool_call_id": call_id, "name": name, "content": result.for_model}
    )
    if any(ev.event == "tool_done" and ev.data.get("undoable") for ev in result.events):
        await store.save_last_write_turn(ctx.user_id, ctx.conversation_id, ctx.turn_id)
        ctx.last_write_turn_id = ctx.turn_id
    return result


async def _search_fallback(
    *,
    target: str,
    prior_calls: int,
    registry: ToolRegistry,
    store: InMemoryStore,
    settings: Settings,
    ctx: ToolContext,
    mode: Mode,
    now: datetime,
    turn_messages: list[dict[str, Any]],
) -> AsyncIterator[SSEEvent]:
    """Answer a search command by searching; nothing is created."""
    calls = prior_calls
    try:
        found = await _fallback_call(
            "search_tasks",
            {"query": target},
            registry=registry,
            store=store,
            settings=settings,
            ctx=ctx,
            mode=mode,
            now=now,
            turn_messages=turn_messages,
        )
        for event in found.events:
            yield event
        tasks = json.loads(found.for_model).get("data") if found.executed_ok else None
        if not isinstance(tasks, list):
            reply = "Mình chưa tìm được danh sách task lúc này, bạn thử lại nhé."
        else:
            calls += 1
            if not tasks:
                reply = f"Mình đã tìm nhưng không thấy task nào khớp “{target}”."
            else:
                titles = "; ".join(f"“{t.get('title', '')}”" for t in tasks[:5])
                more = f" và {len(tasks) - 5} task khác" if len(tasks) > 5 else ""
                reply = f"Mình tìm thấy: {titles}{more}."
    except BEError as exc:
        yield SSEEvent(event="error", data={"code": exc.code, "message": exc.message})
        reply = ""
    if reply:
        yield SSEEvent(event="text", data={"delta": reply})
        turn_messages.append({"role": "assistant", "content": reply})
    yield SSEEvent(event="done", data={"turnId": ctx.turn_id, "model": "small", "toolCalls": calls})


async def _delete_fallback(
    *,
    target: str,
    registry: ToolRegistry,
    store: InMemoryStore,
    settings: Settings,
    ctx: ToolContext,
    mode: Mode,
    now: datetime,
    turn_messages: list[dict[str, Any]],
) -> AsyncIterator[SSEEvent]:
    """Search first, then request deletion of a single exact match, all through `run_tool`.

    `delete_task` is high risk, so `permission.check()` always turns it into a
    `pending_action` ([INV-HARNESS-01], [INV-HARNESS-02]). Several or partial matches are
    listed for the user to choose (05-spec edge case 2).
    """
    calls = 0

    async def call(name: str, args: dict[str, Any]) -> ToolExecutionResult:
        return await _fallback_call(
            name,
            args,
            registry=registry,
            store=store,
            settings=settings,
            ctx=ctx,
            mode=mode,
            now=now,
            turn_messages=turn_messages,
        )

    try:
        found = await call("search_tasks", {"query": target})
        for event in found.events:
            yield event
        tasks = json.loads(found.for_model).get("data") if found.executed_ok else None
        if not isinstance(tasks, list):
            reply = "Mình chưa tìm được danh sách task lúc này, bạn thử lại nhé."
        else:
            calls += 1
            exact = [t for t in tasks if str(t.get("title", "")).casefold() == target.casefold()]
            if not tasks:
                reply = f"Mình đã tìm nhưng không thấy task nào khớp “{target}”."
            elif len(tasks) == 1 and exact:
                deletion = await call("delete_task", {"taskId": str(exact[0]["id"])})
                for event in deletion.events:
                    yield event
                if deletion.executed_ok:
                    calls += 1
                    reply = f"Yêu cầu xoá task “{exact[0]['title']}” đang chờ bạn duyệt."
                else:
                    reply = "Mình chưa tạo được yêu cầu xoá, bạn thử lại nhé."
            else:
                titles = "; ".join(f"“{t.get('title', '')}”" for t in tasks[:5])
                reply = f"Mình thấy các task gần khớp: {titles}. Bạn muốn xoá task nào?"
    except BEError as exc:
        yield SSEEvent(event="error", data={"code": exc.code, "message": exc.message})
        reply = ""
    if reply:
        yield SSEEvent(event="text", data={"delta": reply})
        turn_messages.append({"role": "assistant", "content": reply})
    yield SSEEvent(event="done", data={"turnId": ctx.turn_id, "model": "small", "toolCalls": calls})


def _plan_calls(plan: Plan) -> int:
    deletes = sum(c.tool == "delete_task" for c in plan.commands)
    return len(plan.commands) + deletes + (plan.if_single is not None)


async def _run_plan(
    *,
    plan: Plan,
    registry: ToolRegistry,
    store: InMemoryStore,
    settings: Settings,
    ctx: ToolContext,
    mode: Mode,
    now: datetime,
    turn_messages: list[dict[str, Any]],
) -> AsyncIterator[SSEEvent]:
    """Carry out a fully parsed message. Every call goes through `run_tool`."""
    shared: dict[str, Any] = {
        "registry": registry,
        "store": store,
        "settings": settings,
        "ctx": ctx,
        "mode": mode,
        "now": now,
        "turn_messages": turn_messages,
    }
    calls = 0
    lines: list[str] = []

    def outcome(result: ToolExecutionResult, text: str) -> str:
        if not result.executed_ok:
            return f"Chưa {text}."
        if any(ev.event == "pending_action" for ev in result.events):
            return f"Đang chờ bạn duyệt: {text}."
        return f"Đã {text}."

    if plan.too_many or _plan_calls(plan) > settings.max_tool_steps:
        lines.append(too_many_guide(plan.too_many or len(plan.commands)))
    else:
        try:
            for command in plan.commands:
                if command.tool == "delete_task":
                    async for event in _delete_fallback(target=command.args["query"], **shared):
                        if event.event == "text":
                            lines.append(event.data["delta"])
                            turn_messages.pop()  # kept once, in the combined reply
                        elif event.event == "done":
                            calls += event.data["toolCalls"]
                        else:
                            yield event
                    continue
                result = await _fallback_call(command.tool, command.args, **shared)
                for event in result.events:
                    yield event
                calls += result.executed_ok
                if command.tool != "search_tasks":
                    lines.append(outcome(result, describe(command)))
                    continue
                query = command.args["query"]
                tasks = json.loads(result.for_model).get("data") if result.executed_ok else None
                if not isinstance(tasks, list):
                    lines.append("Mình chưa tìm được danh sách task lúc này, bạn thử lại nhé.")
                    continue
                titles = "; ".join(f"“{t.get('title', '')}”" for t in tasks[:5])
                more = f" và {len(tasks) - 5} task khác" if len(tasks) > 5 else ""
                if not tasks:
                    lines.append(f"Mình đã tìm nhưng không thấy task nào khớp “{query}”.")
                else:
                    lines.append(f"Mình tìm thấy: {titles}{more}.")
                follow = plan.if_single
                if follow is None:
                    continue
                if len(tasks) != 1:
                    lines.append("Không đúng một kết quả nên mình chưa làm gì thêm.")
                    continue
                title = str(tasks[0].get("title", ""))
                args = {"taskId": str(tasks[0]["id"]), **follow.args}
                if follow.tool == "create_reminder":
                    args.setdefault("message", title[:200])
                result = await _fallback_call(follow.tool, args, **shared)
                for event in result.events:
                    yield event
                calls += result.executed_ok
                text = (
                    f"xoá task “{title}”"
                    if follow.tool == "delete_task"
                    else describe(follow, title)
                )
                lines.append(outcome(result, text))
        except BEError as exc:
            yield SSEEvent(event="error", data={"code": exc.code, "message": exc.message})
            lines.append("Có lỗi từ máy chủ nên phần còn lại chưa được thực hiện.")
    reply = "\n".join(lines)
    yield SSEEvent(event="text", data={"delta": reply})
    turn_messages.append({"role": "assistant", "content": reply})
    yield SSEEvent(event="done", data={"turnId": ctx.turn_id, "model": "small", "toolCalls": calls})


async def _persist_turn_and_summary(
    store: InMemoryStore,
    user_id: str,
    conversation_id: str,
    turn_id: str,
    turn_messages: list[dict[str, Any]],
) -> None:
    await store.append_turn_messages(user_id, conversation_id, turn_id, turn_messages)
    history = await store.list_turn_messages_async(user_id, conversation_id)
    summary_text = summarize_older_turns(history)
    if summary_text:
        await store.update_conversation_summary(user_id, conversation_id, summary_text)


async def _fetch_autonomy_mode(
    store: InMemoryStore,
    be: BEClient,
    settings: Settings,
    *,
    user_id: str,
    jwt: str,
    turn_id: str,
) -> Mode:
    """Đọc autonomyMode từ BE (cache 60 giây) ([INV-HARNESS-04])."""
    now_mono = time.monotonic()
    cached = store.get_cached_autonomy_mode(user_id, now_mono, settings.settings_cache_ttl_s)
    if cached is not None:
        return cached

    resp = await be.get("/api/users/me/settings", jwt=jwt, turn_id=turn_id)
    mode: Mode = "by_risk"
    if isinstance(resp.data, dict):
        raw_mode = resp.data.get("autonomyMode")
        if raw_mode in ("ask_always", "by_risk", "auto"):
            mode = raw_mode
    store.set_cached_autonomy_mode(user_id, mode, now_mono)
    return mode


async def handle_turn(
    *,
    user_id: str,
    jwt: str,
    message: str,
    conversation_id: str,
    settings: Settings,
    store: InMemoryStore,
    router: ModelRouter,
    registry: ToolRegistry,
    be: BEClient,
    source: Source = "chat",
    task_kind: TaskKind = "chat",
    now: datetime | None = None,
    count_quota: bool = True,
    autonomy_mode: Mode | None = None,
) -> AsyncIterator[SSEEvent]:
    """Xử lý lượt chat và phát SSE (QĐ-HARNESS-010, [INV-HARNESS-07], [INV-HARNESS-08])."""
    current_now = now or datetime.now(VN_TZ)
    turn_id = str(uuid.uuid4())
    today_str = current_now.astimezone(VN_TZ).date().isoformat()
    tool_calls_count = 0
    tool_attempts = 0
    turn_model = "small"

    greetings = {
        "hi": "Chào bạn! Mình có thể giúp gì cho bạn?",
        "hello": "Chào bạn! Mình có thể giúp gì cho bạn?",
        "chào": "Chào bạn! Mình có thể giúp gì cho bạn?",
        "bye": "Tạm biệt bạn nhé!",
    }
    greeting = (
        greetings.get(message.strip().lower().strip("!., "))
        or mode_help(message)
        or priority_help(message)
        or high_risk_help(message)
        if source == "chat"
        else None
    )
    allowed = True
    if count_quota and settings.daily_message_limit > 0:
        allowed, _ = await store.check_and_increment_quota(
            user_id, today_str, settings.daily_message_limit
        )
    if not allowed:
        yield SSEEvent(
            event="error",
            data={
                "code": "QUOTA_EXCEEDED",
                "message": f"Bạn đã dùng hết {settings.daily_message_limit} tin nhắn hôm nay.",
            },
        )
        yield SSEEvent(
            event="done",
            data={"turnId": turn_id, "model": turn_model, "toolCalls": 0},
        )
        return

    if greeting:
        await _persist_turn_and_summary(
            store,
            user_id,
            conversation_id,
            turn_id,
            [{"role": "user", "content": message}, {"role": "assistant", "content": greeting}],
        )
        yield SSEEvent(event="text", data={"delta": greeting})
        yield SSEEvent(event="done", data={"turnId": turn_id, "model": "small", "toolCalls": 0})
        return

    try:
        mode = autonomy_mode or await _fetch_autonomy_mode(
            store, be, settings, user_id=user_id, jwt=jwt, turn_id=turn_id
        )
    except BEError as exc:
        yield SSEEvent(event="error", data={"code": exc.code, "message": exc.message})
        yield SSEEvent(
            event="done",
            data={"turnId": turn_id, "model": turn_model, "toolCalls": 0},
        )
        return

    system_prompt = build_system_prompt(current_now)
    summary, recent = await store.get_context(user_id, conversation_id, limit_turns=10)
    msgs = build_messages(system_prompt, summary, recent, message)

    ctx = ToolContext(
        user_id=user_id,
        jwt=jwt,
        turn_id=turn_id,
        be=be,
        last_write_turn_id=await store.read_last_write_turn(user_id, conversation_id),
        conversation_id=conversation_id,
    )
    turn_messages: list[dict[str, Any]] = [{"role": "user", "content": message}]
    done_summaries: list[str] = []
    schema_errors = 0
    force_cloud = False

    for step in range(settings.max_tool_steps + 1):
        try:
            resp = await router.complete(
                msgs,
                registry.specs(),
                task_kind=task_kind,
                force_cloud=force_cloud,
            )
            turn_model = resp.model_target
        except RouterError as exc:
            yield SSEEvent(event="error", data={"code": exc.code, "message": exc.message})
            yield SSEEvent(
                event="done",
                data={
                    "turnId": turn_id,
                    "model": turn_model,
                    "toolCalls": tool_calls_count,
                },
            )
            return

        if turn_model == "small" and not force_cloud:
            large_batch = False
            for call in resp.tool_calls:
                if call.name not in ("reprioritize_tasks", "reschedule_tasks"):
                    continue
                try:
                    items = _parse_raw_arguments(call.arguments).get("items")
                except (ValueError, TypeError):
                    continue
                if isinstance(items, list) and len(items) > 5:
                    large_batch = True
                    break
            if large_batch and step < settings.max_tool_steps:
                force_cloud = True
                continue

        if (
            step == 0
            and settings.small_command_parser
            and turn_model == "small"
            and source == "chat"
            and (plan := parse_plan(message, current_now))
        ):
            # Code understood the whole message: the model's answer is not used.
            async for event in _run_plan(
                plan=plan,
                registry=registry,
                store=store,
                settings=settings,
                ctx=ctx,
                mode=mode,
                now=current_now,
                turn_messages=turn_messages,
            ):
                yield event
            await _persist_turn_and_summary(store, user_id, conversation_id, turn_id, turn_messages)
            return

        if (
            any(c.name in ("create_task", "create_reminder") for c in resp.tool_calls)
            and settings.small_search_guard
            and turn_model == "small"
            and source == "chat"
            and tool_attempts < settings.max_tool_steps
            and (query := search_target(message))
        ):
            # The whole response is dropped: the user asked to search, not to create.
            async for event in _search_fallback(
                target=query,
                prior_calls=tool_calls_count,
                registry=registry,
                store=store,
                settings=settings,
                ctx=ctx,
                mode=mode,
                now=current_now,
                turn_messages=turn_messages,
            ):
                yield event
            await _persist_turn_and_summary(store, user_id, conversation_id, turn_id, turn_messages)
            return

        if (
            all(_is_delete_without_id(c.name, c.arguments) for c in resp.tool_calls)
            and step == 0
            and settings.small_delete_fallback
            and turn_model == "small"
            and source == "chat"
            and settings.max_tool_steps >= 2
            and (target := delete_target(message))
        ):
            async for event in _delete_fallback(
                target=target,
                registry=registry,
                store=store,
                settings=settings,
                ctx=ctx,
                mode=mode,
                now=current_now,
                turn_messages=turn_messages,
            ):
                yield event
            await _persist_turn_and_summary(store, user_id, conversation_id, turn_id, turn_messages)
            return

        if not resp.tool_calls:
            if resp.content:
                yield SSEEvent(event="text", data={"delta": resp.content})
                turn_messages.append({"role": "assistant", "content": resp.content})
            await _persist_turn_and_summary(store, user_id, conversation_id, turn_id, turn_messages)
            yield SSEEvent(
                event="done",
                data={
                    "turnId": turn_id,
                    "model": turn_model,
                    "toolCalls": tool_calls_count,
                },
            )
            return

        if step == settings.max_tool_steps or tool_attempts >= settings.max_tool_steps:
            summary_text = (
                "Đã chạm giới hạn 6 bước. Đã thực hiện: " + "; ".join(done_summaries)
                if done_summaries
                else (
                    "Đã chạm giới hạn 6 bước thao tác cho một lượt. "
                    "Bạn gửi tiếp yêu cầu nếu cần làm thêm nhé."
                )
            )
            yield SSEEvent(event="text", data={"delta": summary_text})
            turn_messages.append({"role": "assistant", "content": summary_text})
            await _persist_turn_and_summary(store, user_id, conversation_id, turn_id, turn_messages)
            yield SSEEvent(
                event="done",
                data={
                    "turnId": turn_id,
                    "model": turn_model,
                    "toolCalls": tool_calls_count,
                },
            )
            return

        tool_calls = resp.tool_calls[: settings.max_tool_steps - tool_attempts]
        assistant_msg: dict[str, Any] = {
            "role": "assistant",
            "content": resp.content or None,
            "tool_calls": [
                {
                    "id": tc.id,
                    "type": "function",
                    "function": {
                        "name": tc.name,
                        "arguments": (
                            tc.arguments
                            if isinstance(tc.arguments, str)
                            else json.dumps(tc.arguments, ensure_ascii=False)
                        ),
                    },
                }
                for tc in tool_calls
            ],
        }
        msgs.append(assistant_msg)
        turn_messages.append(assistant_msg)

        abort_after_retries = False
        for tc in tool_calls:
            tool_attempts += 1
            raw_tool_args = tc.arguments
            if settings.small_repair_args and turn_model == "small" and source == "chat":
                try:
                    repaired = repair_tool_args(
                        tc.name, _parse_raw_arguments(tc.arguments), message, current_now
                    )
                    raw_tool_args = repaired
                except ValueError:
                    pass  # unparsable arguments: let run_tool report the schema error
            try:
                result = await run_tool(
                    registry=registry,
                    store=store,
                    settings=settings,
                    tool_name=tc.name,
                    raw_args=raw_tool_args,
                    ctx=ctx,
                    mode=mode,
                    source=source,
                    now=current_now,
                )
            except BEError as exc:
                yield SSEEvent(event="error", data={"code": exc.code, "message": exc.message})
                yield SSEEvent(
                    event="done",
                    data={
                        "turnId": turn_id,
                        "model": turn_model,
                        "toolCalls": tool_calls_count,
                    },
                )
                return

            for ev in result.events:
                yield ev

            if result.executed_ok:
                tool_calls_count += 1
                if result.summary_line:
                    done_summaries.append(result.summary_line)
                if any(
                    ev.event == "tool_done"
                    and ev.data.get("undoable")
                    and tc.name != "undo_last_action"
                    for ev in result.events
                ):
                    await store.save_last_write_turn(user_id, conversation_id, turn_id)
                    ctx.last_write_turn_id = turn_id

            if result.schema_error:
                schema_errors += 1
                if schema_errors > settings.max_schema_retries:
                    if settings.router_mode == "hybrid" and not force_cloud:
                        force_cloud = True
                    else:
                        abort_after_retries = True

            tool_msg = {
                "role": "tool",
                "tool_call_id": tc.id,
                "name": tc.name,
                "content": result.for_model,
            }
            msgs.append(tool_msg)
            turn_messages.append(tool_msg)

        if len(tool_calls) < len(resp.tool_calls):
            summary_text = (
                "Đã chạm giới hạn thao tác cho một lượt. Bạn gửi tiếp yêu cầu nếu cần làm thêm nhé."
            )
            yield SSEEvent(event="text", data={"delta": summary_text})
            turn_messages.append({"role": "assistant", "content": summary_text})
            await _persist_turn_and_summary(store, user_id, conversation_id, turn_id, turn_messages)
            yield SSEEvent(
                event="done",
                data={"turnId": turn_id, "model": turn_model, "toolCalls": tool_calls_count},
            )
            return

        if abort_after_retries:
            fallback_msg = "Mình chưa hiểu đúng tham số yêu cầu, bạn kiểm tra và nói rõ lại nhé."
            if settings.small_command_parser and len(split_actions(message)) > 1:
                fallback_msg = MULTI_STEP_GUIDE
            yield SSEEvent(event="text", data={"delta": fallback_msg})
            turn_messages.append({"role": "assistant", "content": fallback_msg})
            await _persist_turn_and_summary(store, user_id, conversation_id, turn_id, turn_messages)
            yield SSEEvent(
                event="done",
                data={
                    "turnId": turn_id,
                    "model": turn_model,
                    "toolCalls": tool_calls_count,
                },
            )
            return
