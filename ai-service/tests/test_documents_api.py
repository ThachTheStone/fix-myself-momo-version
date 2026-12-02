import asyncio
import json

import httpx

from app.config import Settings
from app.llm.router import LLMResponse
from app.main import create_app
from tests.fake_llm import FakeLLM


async def verify_test_token(token: str) -> str:
    return "test-user"


def frames(body: str) -> list[tuple[str, dict]]:
    events = []
    event = ""
    for line in body.splitlines():
        if line.startswith("event: "):
            event = line[7:]
        elif line.startswith("data: "):
            events.append((event, json.loads(line[6:])))
    return events


async def test_upload_preview_and_edited_approval() -> None:
    requests = []

    def backend(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        return httpx.Response(200, json={"data": {"id": "tree"}, "actionId": "action-1"})

    plan = {"root": {"title": "Dự án", "children": [{"title": "Việc cũ"}]}}
    model = FakeLLM(responses=[LLMResponse(content=json.dumps(plan))])
    async with httpx.AsyncClient(transport=httpx.MockTransport(backend)) as be:
        app = create_app(
            settings=Settings(router_mode="cloud_only"), llm_client=model, http_client=be
        )
        async with app.router.lifespan_context(app):
            app.state.identity_verifier = verify_test_token
            async with httpx.AsyncClient(
                transport=httpx.ASGITransport(app=app), base_url="http://test"
            ) as api:
                response = await api.post(
                    "/ai/documents",
                    files={"file": ("plan.md", "Nội dung", "text/markdown")},
                    headers={"Authorization": "Bearer test-token"},
                )
                assert response.status_code == 200
                pending = next(
                    data for name, data in frames(response.text) if name == "pending_action"
                )
                assert pending["preview"]["kind"] == "tree"
                assert not requests
                invalid = await api.post(
                    f"/ai/actions/{pending['id']}/approve",
                    json={"editedArgs": {"root": {"title": ""}}},
                    headers={"Authorization": "Bearer test-token"},
                )
                assert invalid.status_code == 422
                assert not requests
                approval = await api.post(
                    f"/ai/actions/{pending['id']}/approve",
                    json={"editedArgs": {"root": {"title": "Đã sửa", "children": []}}},
                    headers={"Authorization": "Bearer test-token"},
                )
                assert approval.status_code == 200
                assert any(name == "tool_done" for name, _ in frames(approval.text))
                again = await api.post(
                    f"/ai/actions/{pending['id']}/approve",
                    headers={"Authorization": "Bearer test-token"},
                )
                assert again.status_code == 404
    assert len(requests) == 1
    assert requests[0].url.path == "/api/tasks/tree"
    assert requests[0].headers["authorization"] == "Bearer test-token"
    assert json.loads(requests[0].content)["root"]["title"] == "Đã sửa"
    assert requests[0].headers["idempotency-key"]


async def test_upload_rejects_invalid_file_before_model() -> None:
    model = FakeLLM()
    app = create_app(settings=Settings(), llm_client=model)
    async with app.router.lifespan_context(app):
        app.state.identity_verifier = verify_test_token
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://test"
        ) as api:
            response = await api.post(
                "/ai/documents",
                files={"file": ("plan.docx", b"data")},
                headers={"Authorization": "Bearer test-token"},
            )
            oversized = await api.post(
                "/ai/documents",
                files={"file": ("plan.txt", b"x" * (2 * 1024 * 1024 + 1))},
                headers={"Authorization": "Bearer test-token"},
            )
    assert response.status_code == 415
    assert response.json()["detail"]["code"] == "DOC_TYPE_UNSUPPORTED"
    assert oversized.status_code == 413
    assert not model.calls


async def test_approval_timeout_retries_same_content_and_key() -> None:
    keys = []
    saved = {}

    def backend(request: httpx.Request) -> httpx.Response:
        key = request.headers["idempotency-key"]
        keys.append(key)
        saved.setdefault(key, json.loads(request.content))
        if len(keys) == 1:
            raise httpx.ReadTimeout("response lost", request=request)
        return httpx.Response(200, json={"data": {"id": "tree"}, "actionId": "action"})

    plan = {"root": {"title": "Dự án", "children": []}}
    model = FakeLLM(responses=[LLMResponse(content=json.dumps(plan))])
    async with httpx.AsyncClient(transport=httpx.MockTransport(backend)) as be:
        app = create_app(
            settings=Settings(router_mode="cloud_only"), llm_client=model, http_client=be
        )
        async with app.router.lifespan_context(app):
            app.state.identity_verifier = verify_test_token
            async with httpx.AsyncClient(
                transport=httpx.ASGITransport(app=app), base_url="http://test"
            ) as api:
                headers = {"Authorization": "Bearer test-token"}
                upload = await api.post(
                    "/ai/documents", files={"file": ("plan.txt", "Tài liệu")}, headers=headers
                )
                pending = next(
                    data for name, data in frames(upload.text) if name == "pending_action"
                )
                url = f"/ai/actions/{pending['id']}/approve"
                first = await api.post(
                    url, json={"editedArgs": {"root": {"title": "Đã sửa"}}}, headers=headers
                )
                assert any(name == "error" for name, _ in frames(first.text))
                assert frames(first.text)[-1][1]["toolCalls"] == 0
                changed = await api.post(
                    url, json={"editedArgs": {"root": {"title": "Khác"}}}, headers=headers
                )
                assert changed.status_code == 409
                retry = await api.post(url, headers=headers)
                assert any(name == "tool_done" for name, _ in frames(retry.text))
    assert len(keys) == 2 and keys[0] == keys[1]
    assert len(saved) == 1
    assert next(iter(saved.values()))["root"]["title"] == "Đã sửa"


async def test_concurrent_approval_runs_once() -> None:
    started = asyncio.Event()
    release = asyncio.Event()
    requests = []

    async def backend(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        started.set()
        await release.wait()
        return httpx.Response(200, json={"data": {"id": "tree"}, "actionId": "action"})

    model = FakeLLM(responses=[LLMResponse(content='{"root":{"title":"Dự án"}}')])
    async with httpx.AsyncClient(transport=httpx.MockTransport(backend)) as be:
        app = create_app(
            settings=Settings(router_mode="cloud_only"), llm_client=model, http_client=be
        )
        async with app.router.lifespan_context(app):
            app.state.identity_verifier = verify_test_token
            async with httpx.AsyncClient(
                transport=httpx.ASGITransport(app=app), base_url="http://test"
            ) as api:
                headers = {"Authorization": "Bearer test-token"}
                upload = await api.post(
                    "/ai/documents", files={"file": ("plan.txt", "Tài liệu")}, headers=headers
                )
                pending = next(
                    data for name, data in frames(upload.text) if name == "pending_action"
                )
                url = f"/ai/actions/{pending['id']}/approve"
                first = asyncio.create_task(api.post(url, headers=headers))
                await asyncio.wait_for(started.wait(), timeout=5)
                second = await api.post(url, headers=headers)
                release.set()
                response = await first
                assert second.status_code == 404
                assert any(name == "tool_done" for name, _ in frames(response.text))
    assert len(requests) == 1
