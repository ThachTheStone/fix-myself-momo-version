from __future__ import annotations

import asyncio
from contextlib import suppress

import httpx
import pytest

from app.config import Settings
from app.llm.health import check_endpoints, monitor_small_model
from app.llm.router import LLMResponse, ModelRouter, SmallHealthState


async def test_periodic_probe_marks_down_and_recovers() -> None:
    responses = iter([503, 503, 200, 200, 200])
    reached_five = asyncio.Event()

    class ObservedHealth(SmallHealthState):
        observations: list[bool]

        def __init__(self) -> None:
            super().__init__()
            self.observations = []

        async def probe(self, client, base_url, *, update=True):
            result = await super().probe(client, base_url, update=update)
            self.observations.append(self.small_down)
            if len(self.observations) == 5:
                reached_five.set()
            return result

    health = ObservedHealth()
    settings = Settings(small_health_interval_s=0.01, supabase_db_url="")
    async with httpx.AsyncClient(
        transport=httpx.MockTransport(lambda request: httpx.Response(next(responses)))
    ) as client:
        task = asyncio.create_task(monitor_small_model(client, settings, health))
        try:
            await asyncio.wait_for(reached_five.wait(), timeout=2)
        finally:
            task.cancel()
            with suppress(asyncio.CancelledError):
                await task
    assert health.observations == [False, True, True, True, False]


async def test_public_health_request_does_not_change_circuit_state() -> None:
    health = SmallHealthState()
    settings = Settings(supabase_db_url="")
    async with httpx.AsyncClient(
        transport=httpx.MockTransport(lambda request: httpx.Response(503))
    ) as client:
        assert (await check_endpoints(client, settings, health))["small"] == "down"
        assert (await check_endpoints(client, settings, health))["small"] == "down"
    assert not health.small_down


async def test_down_state_routes_to_cloud_until_recovered() -> None:
    class FakeClient:
        calls: list[str]

        def __init__(self):
            self.calls = []

        async def complete(self, messages, tools, *, target, timeout_s, max_tokens):
            self.calls.append(target)
            return LLMResponse(content="ok", model_target=target)

    client = FakeClient()
    health = SmallHealthState()
    health.record_failure()
    health.record_failure()
    router = ModelRouter(
        Settings(router_mode="hybrid", supabase_db_url=""), client=client, health=health
    )
    assert (await router.complete([], [])).model_target == "cloud"
    for _ in range(3):
        health.record_success()
    assert (await router.complete([], [])).model_target == "small"
    assert client.calls == ["cloud", "small"]


def test_probe_interval_must_be_positive() -> None:
    with pytest.raises(ValueError):
        Settings(small_health_interval_s=0)


async def test_ten_concurrent_chats_overflow_to_cloud() -> None:
    class LoadClient:
        def __init__(self) -> None:
            self.small_started = asyncio.Event()
            self.release_small = asyncio.Event()
            self.targets: list[str] = []

        async def complete(self, messages, tools, *, target, timeout_s, max_tokens):
            self.targets.append(target)
            if target == "small":
                self.small_started.set()
                await self.release_small.wait()
            return LLMResponse(content="ok", model_target=target)

    client = LoadClient()
    settings = Settings(router_mode="hybrid", small_max_concurrency=1, supabase_db_url="")
    router = ModelRouter(settings, client=client)
    first = asyncio.create_task(router.complete([], []))
    await asyncio.wait_for(client.small_started.wait(), timeout=1)
    try:
        overflow = await asyncio.wait_for(
            asyncio.gather(*(router.complete([], []) for _ in range(9))), timeout=2
        )
        assert all(result.model_target == "cloud" for result in overflow)
    finally:
        client.release_small.set()
        first_result = await first
    assert first_result.model_target == "small"
    assert client.targets.count("small") == 1
    assert client.targets.count("cloud") == 9


async def test_small_failure_during_call_falls_back_to_cloud() -> None:
    class FailingSmallClient:
        def __init__(self) -> None:
            self.targets: list[str] = []

        async def complete(self, messages, tools, *, target, timeout_s, max_tokens):
            self.targets.append(target)
            if target == "small":
                raise httpx.ConnectError("model became unavailable")
            return LLMResponse(content="ok", model_target=target)

    client = FailingSmallClient()
    router = ModelRouter(Settings(router_mode="hybrid", supabase_db_url=""), client=client)
    result = await router.complete([], [])
    assert result.model_target == "cloud"
    assert client.targets == ["small", "cloud"]
