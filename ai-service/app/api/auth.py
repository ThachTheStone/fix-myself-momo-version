from __future__ import annotations

import httpx
from fastapi import HTTPException, Request


def extract_bearer_token(authorization: str | None) -> str:
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="Thiếu Authorization Bearer JWT")
    token = authorization[len("Bearer ") :].strip()
    if not token:
        raise HTTPException(status_code=401, detail="JWT rỗng")
    return token


async def authenticate(request: Request, authorization: str | None) -> tuple[str, str]:
    token = extract_bearer_token(authorization)
    state = request.app.state
    verifier = getattr(state, "identity_verifier", None)
    if verifier is not None:
        return token, await verifier(token)
    settings = state.settings
    if not settings.supabase_url or not settings.supabase_anon_key:
        raise HTTPException(status_code=503, detail="Chưa cấu hình xác thực")
    try:
        response = await state.http_client.get(
            f"{settings.supabase_url.rstrip('/')}/auth/v1/user",
            headers={"Authorization": f"Bearer {token}", "apikey": settings.supabase_anon_key},
            timeout=10.0,
        )
    except httpx.HTTPError as exc:
        raise HTTPException(status_code=503, detail="Không kết nối được dịch vụ xác thực") from exc
    if response.status_code in (401, 403):
        raise HTTPException(status_code=401, detail="JWT không hợp lệ hoặc đã hết hạn")
    if response.status_code != 200:
        raise HTTPException(status_code=503, detail="Dịch vụ xác thực không khả dụng")
    try:
        identity = response.json()
        user_id = identity.get("id") if isinstance(identity, dict) else None
    except ValueError:
        user_id = None
    if not isinstance(user_id, str) or not user_id.strip():
        raise HTTPException(status_code=503, detail="Phản hồi xác thực không hợp lệ")
    return token, user_id
