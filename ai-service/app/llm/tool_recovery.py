"""Conservative recovery of one local model tool call from returned token bytes."""

from __future__ import annotations

import json
import re
from typing import Any

_CALL = re.compile(r"\A\s*<tool_call>\s*(\{.*)\s*</tool_call>\s*\Z", re.DOTALL)


def _unique_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Duplicate JSON key")
        result[key] = value
    return result


def recover_tool_call(raw: str, allowed_names: set[str]) -> tuple[str, dict[str, Any]] | None:
    """Parse exactly one wrapper; permit only one missing final object brace."""
    if len(raw) > 16_384:
        return None
    match = _CALL.fullmatch(raw)
    if not match:
        return None
    body = match.group(1).strip()

    def reject_constant(_: str) -> None:
        raise ValueError("Non-finite JSON number")

    for candidate in (body, body + "}"):
        try:
            value = json.loads(
                candidate, object_pairs_hook=_unique_object, parse_constant=reject_constant
            )
        except (ValueError, RecursionError):
            continue
        if (
            isinstance(value, dict)
            and set(value) == {"name", "arguments"}
            and isinstance(value["name"], str)
            and value["name"] in allowed_names
            and isinstance(value["arguments"], dict)
        ):
            return value["name"], value["arguments"]
    return None


def token_bytes_text(logprobs: Any) -> str | None:
    """Decode bytes supplied by OpenAI-compatible token logprobs without guessing."""
    content = (
        logprobs.get("content")
        if isinstance(logprobs, dict)
        else getattr(logprobs, "content", None)
    )
    if not isinstance(content, list) or not content:
        return None
    output = bytearray()
    try:
        for entry in content:
            data = entry.get("bytes") if isinstance(entry, dict) else getattr(entry, "bytes", None)
            if not isinstance(data, (list, bytes, bytearray)):
                return None
            output.extend(data)
            if len(output) > 16_384:
                return None
        return output.decode("utf-8", errors="strict")
    except (TypeError, ValueError, UnicodeDecodeError):
        return None
