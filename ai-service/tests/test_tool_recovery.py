from __future__ import annotations

from types import SimpleNamespace

import pytest

from app.config import Settings
from app.llm.router import LiteLLMClient
from app.llm.tool_recovery import recover_tool_call, token_bytes_text

VALID = (
    '<tool_call>\r\n{"name":"set_priority","arguments":{"taskId":"QA-1","priority":2}}'
    "\r\n</tool_call>"
)
ONE_MISSING = (
    '<tool_call>\r\n{"name":"set_priority","arguments":{"taskId":"QA-1","priority":2}'
    "\r\n</tool_call>"
)


@pytest.mark.parametrize("raw", [VALID, ONE_MISSING])
def test_recovers_only_complete_fields_with_at_most_one_final_brace(raw):
    assert recover_tool_call(raw, {"set_priority"}) == (
        "set_priority",
        {"taskId": "QA-1", "priority": 2},
    )


@pytest.mark.parametrize(
    "raw",
    [
        '<tool_call>{"name":"set_priority","arguments":{"taskId":"QA-1"</tool_call>',
        '<tool_call>{"name":"delete_task","arguments":{}}</tool_call>',
        '<tool_call>{"name":"set_priority","arguments":{},"extra":1}</tool_call>',
        '<tool_call>{"name":"set_priority","name":"set_priority","arguments":{}}</tool_call>',
        '<tool_call>{"name":"set_priority","arguments":{"priority":NaN}}</tool_call>',
        '<tool_call>{"name":"set_priority","arguments":{}}</tool_call> extra',
        '<tool_call>{"name":"set_priority","arguments":{}}</tool_call>' * 2,
        '<tool_call>{"name":"set_priority","arguments":"bad"}</tool_call>',
    ],
)
def test_ambiguous_or_unlisted_calls_are_rejected(raw):
    assert recover_tool_call(raw, {"set_priority"}) is None


def test_token_bytes_require_complete_valid_utf8():
    assert token_bytes_text({"content": [{"bytes": [0xC3]}, {"bytes": [0xA9]}]}) == "é"
    assert token_bytes_text({"content": [{"bytes": [0xC3]}]}) is None
    assert token_bytes_text({"content": [{"token": "x"}]}) is None


@pytest.mark.parametrize(
    "enabled,finish,content,expected",
    [
        (True, "stop", "", True),
        (False, "stop", "", False),
        (True, "length", "", False),
        (True, "stop", "Some answer", False),
    ],
)
async def test_client_only_recovers_opted_in_empty_completed_local_response(
    monkeypatch, enabled, finish, content, expected
):
    seen = {}

    async def completion(**kwargs):
        seen.update(kwargs)
        logprobs = SimpleNamespace(
            content=[SimpleNamespace(bytes=list(ONE_MISSING.encode("utf-8")))]
        )
        choice = SimpleNamespace(
            message=SimpleNamespace(content=content, tool_calls=[]),
            finish_reason=finish,
            logprobs=logprobs,
        )
        return SimpleNamespace(choices=[choice])

    monkeypatch.setattr("app.llm.router.litellm.acompletion", completion)
    client = LiteLLMClient(Settings(small_recover_tool_calls=enabled))
    result = await client.complete(
        [{"role": "user", "content": "test"}],
        [{"type": "function", "function": {"name": "set_priority"}}],
        target="small",
        timeout_s=5,
        max_tokens=100,
    )
    assert bool(result.tool_calls) is expected
    assert ("logprobs" in seen) is enabled
    if expected:
        assert result.tool_calls[0].recovered is True
        assert result.tool_calls[0].arguments == {"taskId": "QA-1", "priority": 2}


async def test_client_prefers_native_tool_calls_over_recovered_tokens(monkeypatch):
    async def completion(**kwargs):
        native = SimpleNamespace(
            id="native", function=SimpleNamespace(name="set_priority", arguments='{"priority":1}')
        )
        return SimpleNamespace(
            choices=[
                SimpleNamespace(
                    message=SimpleNamespace(content="", tool_calls=[native]),
                    finish_reason="stop",
                    logprobs=SimpleNamespace(
                        content=[SimpleNamespace(bytes=list(ONE_MISSING.encode("utf-8")))]
                    ),
                )
            ]
        )

    monkeypatch.setattr("app.llm.router.litellm.acompletion", completion)
    client = LiteLLMClient(Settings(small_recover_tool_calls=True))
    result = await client.complete(
        [],
        [{"type": "function", "function": {"name": "set_priority"}}],
        target="small",
        timeout_s=5,
        max_tokens=100,
    )
    assert len(result.tool_calls) == 1
    assert result.tool_calls[0].id == "native"
    assert result.tool_calls[0].recovered is False
