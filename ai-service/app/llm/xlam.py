"""Experimental xLAM JSON-call adapter. Not wired into the service runtime."""

from __future__ import annotations

import json
from typing import Any

from app.llm.router import LLMResponse, ToolCallSpec
from app.llm.specialists import Router


class XLAMRouter:
    def __init__(self, model: Router) -> None:
        self.model = model

    async def complete(
        self, messages: list[dict[str, Any]], tools: list[dict[str, Any]], **kwargs: Any
    ) -> LLMResponse:
        if not tools:
            return await self.model.complete(messages, [], **kwargs)
        schemas = [tool["function"] for tool in tools]
        instruction = (
            "You have access to tools. When using tools, output only a single JSON array "
            'of objects with exactly the keys "name" and "arguments". '
            "If a required parameter is missing, ask for clarification. "
            "For casual conversation, answer directly in plain text. Available tools:\n"
            + json.dumps(schemas, ensure_ascii=False)
        )
        system_context = "\n".join(
            str(message.get("content") or "")
            for message in messages
            if message.get("role") == "system"
        )
        new_messages = [
            {"role": "system", "content": f"{system_context}\n\n{instruction}"},
            *(message for message in messages if message.get("role") != "system"),
        ]
        response = await self.model.complete(new_messages, [], **kwargs)
        text = response.content.strip()
        try:
            parsed = json.loads(text)
        except (ValueError, TypeError):
            return response
        valid_names = {schema["name"] for schema in schemas}
        if not isinstance(parsed, list) or not parsed:
            return LLMResponse(content="Mình chưa thể phân tích yêu cầu, bạn nói rõ hơn nhé.")
        if not all(
            isinstance(item, dict)
            and set(item) == {"name", "arguments"}
            and isinstance(item["name"], str)
            and item["name"] in valid_names
            and isinstance(item["arguments"], dict)
            for item in parsed
        ):
            return LLMResponse(content="Mình chưa thể phân tích yêu cầu, bạn nói rõ hơn nhé.")
        return LLMResponse(
            tool_calls=[
                ToolCallSpec(id=f"xlam_{index}", name=item["name"], arguments=item["arguments"])
                for index, item in enumerate(parsed)
            ]
        )
