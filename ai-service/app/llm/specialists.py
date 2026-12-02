"""Experimental two-model dispatcher; intentionally not enabled by the service."""

from __future__ import annotations

import json
import re
import unicodedata
from typing import Any, Protocol

from app.llm.router import LLMResponse, ToolCallSpec


def _plain(text: str) -> str:
    text = unicodedata.normalize("NFKD", text.casefold()).replace("đ", "d")
    return " ".join("".join(ch for ch in text if not unicodedata.combining(ch)).split())


def priority_specialist_route(message: str) -> bool:
    """Experimental routing for explicit, single-purpose task creation only."""
    text = _plain(message)
    if not re.match(r"^(them viec|them task|tao viec|tao task|luu cong viec|viec gap)\b", text):
        return False
    if re.search(
        r"\b(hom nay|ngay mai|ngay mot|sang|chieu|toi nay|toi mai|tuan|thu [2-7]|"
        r"t[2-7]|cn|deadline|nhac)\b|\d{1,2}[/:-]\d{1,2}",
        text,
    ):
        return False
    return bool(re.search(r"\b(uu tien|uoc luong|mat khoang|viec gap)\b", text))


def personal_task_read(message: str) -> bool:
    """Route explicit requests for a user's actual tasks to the tool specialist."""
    text = _plain(message)
    has_tasks = bool(re.search(r"\b(task|cong viec|viec)\b", text))
    personal = bool(re.search(r"\b(cua toi|cua minh|hien co|chua xong|chua hoan thanh)\b", text))
    read_request = bool(re.search(r"\b(tom tat|liet ke|xem|con|nhung|danh sach)\b", text))
    return has_tasks and personal and read_request


class Router(Protocol):
    async def complete(
        self, messages: list[dict[str, Any]], tools: list[dict[str, Any]], **kwargs: Any
    ) -> LLMResponse: ...


class TaskSpecialistRouter:
    """Experimental per-turn selection; the usual agent still validates and executes tools."""

    def __init__(self, base: Router, priority: Router, fallback: Router | None = None) -> None:
        self.base = base
        self.priority = priority
        self.fallback = fallback

    @staticmethod
    def _literal_match(call: ToolCallSpec, user_text: str) -> bool | None:
        key = {"create_task": "title", "create_reminder": "message", "search_tasks": "query"}.get(
            call.name
        )
        if not key:
            return None
        try:
            args = json.loads(call.arguments) if isinstance(call.arguments, str) else call.arguments
        except (ValueError, TypeError):
            return False
        value = args.get(key) if isinstance(args, dict) else None
        return isinstance(value, str) and bool(value.strip()) and _plain(value) in _plain(user_text)

    async def complete(
        self, messages: list[dict[str, Any]], tools: list[dict[str, Any]], **kwargs: Any
    ) -> LLMResponse:
        user_text = next(
            (str(m.get("content") or "") for m in reversed(messages) if m.get("role") == "user"), ""
        )
        selected = self.priority if tools and priority_specialist_route(user_text) else self.base
        try:
            result = await selected.complete(messages, tools, **kwargs)
        except Exception:
            if selected is self.base:
                raise
            result = await self.base.complete(messages, tools, **kwargs)
        if not self.fallback or not tools:
            return result
        empty = not result.tool_calls and not result.content.strip()
        drift = (
            len(result.tool_calls) == 1
            and self._literal_match(result.tool_calls[0], user_text) is False
        )
        if not (empty or drift):
            return result
        try:
            other = await self.fallback.complete(messages, tools, **kwargs)
        except Exception:
            return result
        if empty:
            return other if other.tool_calls or other.content.strip() else result
        if (
            len(other.tool_calls) == 1
            and other.tool_calls[0].name == result.tool_calls[0].name
            and self._literal_match(other.tool_calls[0], user_text) is True
        ):
            return other
        return result


class SpecialistRouter:
    """Classify the request with the dialogue model, then delegate tool work.

    A malformed classification defaults to the tool specialist. The specialist
    remains responsible for subsequent tool-result messages and can continue a
    multi-step workflow. Neither model executes actions itself.
    """

    def __init__(self, dialogue: Router, tools: Router) -> None:
        self.dialogue = dialogue
        self.tools = tools
        self.decisions: list[str] = []

    async def complete(
        self, messages: list[dict[str, Any]], tools: list[dict[str, Any]], **kwargs: Any
    ) -> LLMResponse:
        last_user = next(
            (i for i in range(len(messages) - 1, -1, -1) if messages[i].get("role") == "user"), -1
        )
        if not tools:
            return await self.dialogue.complete(messages, [], **kwargs)
        if any(message.get("role") == "tool" for message in messages[last_user + 1 :]):
            return await self.tools.complete(messages, tools, **kwargs)

        user_text = next(
            (str(m.get("content") or "") for m in reversed(messages) if m.get("role") == "user"), ""
        )
        if personal_task_read(user_text):
            self.decisions.append("TOOL")
            return await self.tools.complete(messages, tools, **kwargs)
        prompt = [
            {
                "role": "system",
                "content": (
                    "Phân loại yêu cầu: nếu cần xem, tạo, sửa, xóa, nhắc việc hoặc thao tác "
                    "dữ liệu, trả lời TOOL. Nếu chỉ trò chuyện hay hỏi kiến thức và không "
                    "cần dữ liệu người dùng, trả lời CHAT. Chỉ trả lời một từ TOOL hoặc CHAT."
                ),
            },
            {"role": "user", "content": user_text},
        ]
        try:
            route = (
                (await self.dialogue.complete(prompt, [], task_kind="chat")).content.strip().upper()
            )
        except Exception:
            route = "TOOL"
        self.decisions.append("CHAT" if route == "CHAT" else "TOOL")
        if route == "CHAT":
            return await self.dialogue.complete(messages, [], **kwargs)
        return await self.tools.complete(messages, tools, **kwargs)


class ToolFirstRouter:
    """Prototype: let the tool model decide first, then polish plain responses."""

    def __init__(self, dialogue: Router, tools: Router) -> None:
        self.dialogue = dialogue
        self.tools = tools
        self.decisions: list[str] = []

    async def complete(
        self, messages: list[dict[str, Any]], tools: list[dict[str, Any]], **kwargs: Any
    ) -> LLMResponse:
        if not tools:
            return await self.dialogue.complete(messages, [], **kwargs)
        response = await self.tools.complete(messages, tools, **kwargs)
        if response.tool_calls or not response.content.strip():
            self.decisions.append("TOOL")
            return response
        # Never rewrite the result of a tool: it may be a pending approval or error.
        last_user = next(
            (i for i in range(len(messages) - 1, -1, -1) if messages[i].get("role") == "user"),
            -1,
        )
        if any(message.get("role") == "tool" for message in messages[last_user + 1 :]):
            self.decisions.append("TOOL_RESULT")
            return response
        self.decisions.append("DIALOGUE")
        # Preserve the first model's answer on failure; it may contain a clarification.
        prompt = [
            *messages,
            {"role": "assistant", "content": response.content},
            {
                "role": "user",
                "content": (
                    "Viết lại câu trả lời vừa rồi tự nhiên và ngắn gọn, giữ nguyên ý; "
                    "không nói đã thực hiện thao tác nếu chưa có kết quả tool."
                ),
            },
        ]
        try:
            rewritten = await self.dialogue.complete(prompt, [], **kwargs)
            return rewritten if rewritten.content.strip() and not rewritten.tool_calls else response
        except Exception:
            return response
