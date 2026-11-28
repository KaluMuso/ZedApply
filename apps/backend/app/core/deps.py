"""Shared FastAPI dependencies."""
from typing import Callable

import threading

from fastapi import Depends, Header, HTTPException, status
from fastapi.concurrency import run_in_threadpool
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from jose import jwt, JWTError
from supabase import Client, create_client

from app.core.admin_auth import _admin_key_matches, constant_time_key_match
from app.core.config import Settings, get_settings
from app.core.tier_gating import verify_tier_access
from app.lib.supabase_resilience import disable_http2, execute_with_retry

security = HTTPBearer()
security_optional = HTTPBearer(auto_error=False)


_shared_client: Client | None = None
_shared_lock = threading.Lock()


def _build_supabase_client() -> Client:
    settings = get_settings()
    client = create_client(settings.supabase_url, settings.supabase_key)
    return disable_http2(client, keepalive_seconds=settings.supabase_keepalive_seconds)


def get_supabase() -> Client:
    """Process-wide Supabase client (HTTP/1.1, short keep-alive).

    Previously a fresh client was built per request, which paid a full
    TCP+TLS handshake to Supabase on every API call. We now reuse one
    client whose PostgREST session keeps idle connections for only
    ``SUPABASE_KEEPALIVE_SECONDS`` (default 15s) — well under the Oracle
    NAT idle-drop window — and ``execute_with_retry`` still covers any
    drop. Set ``SUPABASE_REUSE_CLIENT=false`` to restore the old
    per-request behaviour as a kill switch.
    """
    settings = get_settings()
    if not settings.supabase_reuse_client:
        return _build_supabase_client()
    global _shared_client
    if _shared_client is None:
        with _shared_lock:
            if _shared_client is None:
                _shared_client = _build_supabase_client()
    return _shared_client


async def get_current_user_id(
    credentials: HTTPAuthorizationCredentials = Depends(security),
    settings: Settings = Depends(get_settings),
) -> str:
    try:
        payload = jwt.decode(credentials.credentials, settings.jwt_secret, algorithms=[settings.jwt_algorithm])
        user_id: str | None = payload.get("sub")
        if user_id is None:
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid token: missing subject")
        return user_id
    except JWTError as e:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail=f"Invalid token: {str(e)}")


async def get_current_user(
    credentials: HTTPAuthorizationCredentials = Depends(security),
    settings: Settings = Depends(get_settings),
    supabase: Client = Depends(get_supabase),
) -> dict:
    """Return full user dict including role. Use this when you need role checks."""
    try:
        payload = jwt.decode(credentials.credentials, settings.jwt_secret, algorithms=[settings.jwt_algorithm])
        user_id: str | None = payload.get("sub")
        if user_id is None:
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid token")
    except JWTError as e:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail=f"Invalid token: {str(e)}")

    # Blocking DB I/O runs in the threadpool so it never stalls the event loop.
    result = await run_in_threadpool(
        execute_with_retry,
        lambda: supabase.table("users")
        .select("id, phone, role, last_active_at")
        .eq("id", user_id)
        .limit(1)
        .execute(),
    )
    if not result.data:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User not found")

    user = result.data[0]
    from app.services.user_activity import touch_user_activity

    await run_in_threadpool(
        touch_user_activity, supabase, user_id, last_active_at=user.get("last_active_at")
    )
    return user


def is_superadmin(user: dict) -> bool:
    """Check if user has superadmin role."""
    return user.get("role") == "superadmin"


def is_admin_or_superadmin(user: dict) -> bool:
    """Check if user has admin-level access."""
    return user.get("role") in {"admin", "superadmin"}


async def require_superadmin(current_user: dict = Depends(get_current_user)) -> dict:
    """Dependency that 403s if the caller is not a superadmin."""
    if not is_superadmin(current_user):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Superadmin only")
    return current_user


async def require_admin(current_user: dict = Depends(get_current_user)) -> dict:
    """Dependency that 403s if the caller is not admin or superadmin."""
    if not is_admin_or_superadmin(current_user):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Admin only")
    return current_user


def _ingest_key_matches(
    settings: Settings,
    ingest_api_key: str | None,
    x_ingest_api_key: str | None,
) -> bool:
    supplied = ingest_api_key or x_ingest_api_key
    expected = (settings.ingest_api_key or "").strip()
    return constant_time_key_match(supplied, expected)


async def require_admin_api_key_or_superadmin(
    credentials: HTTPAuthorizationCredentials | None = Depends(security_optional),
    admin_api_key: str | None = Header(None, alias="ADMIN_API_KEY"),
    x_admin_api_key: str | None = Header(None, alias="X-ADMIN-API-KEY"),
    ingest_api_key: str | None = Header(None, alias="INGEST_API_KEY"),
    x_ingest_api_key: str | None = Header(None, alias="X-INGEST-API-KEY"),
    settings: Settings = Depends(get_settings),
    supabase: Client = Depends(get_supabase),
) -> dict:
    """Superadmin Bearer JWT or admin/service API key (ADMIN_API_KEY / INGEST_API_KEY)."""
    if _admin_key_matches(
        settings,
        admin_api_key,
        x_admin_api_key,
        ingest_api_key,
        x_ingest_api_key,
    ):
        return {"auth": "api_key", "id": None, "role": "service"}

    if not credentials:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Superadmin token or admin API key required",
        )

    try:
        payload = jwt.decode(
            credentials.credentials,
            settings.jwt_secret,
            algorithms=[settings.jwt_algorithm],
        )
        user_id: str | None = payload.get("sub")
        if user_id is None:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid token"
            )
    except JWTError as e:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail=f"Invalid token: {str(e)}"
        )

    result = await run_in_threadpool(
        execute_with_retry,
        lambda: supabase.table("users").select("id, phone, role").eq("id", user_id).limit(1).execute(),
    )
    if not result.data:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User not found")

    user = result.data[0]
    if not is_superadmin(user):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Superadmin only")
    return user


async def require_admin_or_ingest_key(
    credentials: HTTPAuthorizationCredentials | None = Depends(security_optional),
    ingest_api_key: str | None = Header(None, alias="INGEST_API_KEY"),
    x_ingest_api_key: str | None = Header(None, alias="X-INGEST-API-KEY"),
    settings: Settings = Depends(get_settings),
    supabase: Client = Depends(get_supabase),
) -> dict:
    """Admin JWT (Bearer) or n8n/service ingest key (INGEST_API_KEY header)."""
    if _ingest_key_matches(settings, ingest_api_key, x_ingest_api_key):
        return {"auth": "ingest", "role": "service"}

    if not credentials:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Admin token or ingest API key required",
        )

    try:
        payload = jwt.decode(
            credentials.credentials,
            settings.jwt_secret,
            algorithms=[settings.jwt_algorithm],
        )
        user_id: str | None = payload.get("sub")
        if user_id is None:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid token"
            )
    except JWTError as e:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail=f"Invalid token: {str(e)}"
        )

    result = await run_in_threadpool(
        execute_with_retry,
        lambda: supabase.table("users").select("id, phone, role").eq("id", user_id).limit(1).execute(),
    )
    if not result.data:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User not found")

    user = result.data[0]
    if not is_admin_or_superadmin(user):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Admin only")
    return user


def require_tier_access(required_feature: str) -> Callable:
    """FastAPI dependency factory for subscription tier gates.

    Usage:
        @router.get("/...", dependencies=[Depends(require_tier_access("job_matches"))])
    """

    async def _dependency(
        user_id: str = Depends(get_current_user_id),
        supabase: Client = Depends(get_supabase),
        current_user: dict = Depends(get_current_user),
    ) -> str:
        return await verify_tier_access(
            required_feature,
            user_id,
            supabase,
            is_superadmin=is_superadmin(current_user),
        )

    return _dependency
