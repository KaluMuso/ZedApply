"""Shared auth for n8n / admin cron endpoints."""
from __future__ import annotations

import hmac
import logging

from fastapi import Header, HTTPException

from app.core.config import Settings, resolve_admin_api_key

logger = logging.getLogger(__name__)


def constant_time_key_match(supplied: str | None, expected: str) -> bool:
    """Constant-time compare for API keys (timing side-channel mitigation)."""
    if not supplied or not expected:
        return False
    return hmac.compare_digest(supplied, expected)


def _supplied_service_key(
    admin_api_key: str | None,
    x_admin_api_key: str | None,
    ingest_api_key: str | None,
    x_ingest_api_key: str | None,
) -> str | None:
    return admin_api_key or x_admin_api_key or ingest_api_key or x_ingest_api_key


def _admin_key_matches(
    settings: Settings,
    admin_api_key: str | None,
    x_admin_api_key: str | None,
    ingest_api_key: str | None,
    x_ingest_api_key: str | None,
) -> bool:
    """Privileged admin routes: ADMIN_API_KEY only, with a legacy transition.

    When ADMIN_API_KEY is unset (single-secret deployments), INGEST_API_KEY is
    still accepted with a deprecation warning so existing n8n/OCI envs keep
    working until operators set a separate admin key.
    """
    supplied = _supplied_service_key(
        admin_api_key,
        x_admin_api_key,
        ingest_api_key,
        x_ingest_api_key,
    )
    if not supplied:
        return False

    admin_expected = resolve_admin_api_key(settings)
    if admin_expected and constant_time_key_match(supplied, admin_expected):
        return True

    ingest_expected = (settings.ingest_api_key or "").strip()
    if not admin_expected and ingest_expected:
        if constant_time_key_match(supplied, ingest_expected):
            logger.warning(
                "Privileged admin route authenticated via INGEST_API_KEY only; "
                "set ADMIN_API_KEY to separate cron vs privileged access"
            )
            return True

    return False


def _cron_key_matches(
    settings: Settings,
    admin_api_key: str | None,
    x_admin_api_key: str | None,
    ingest_api_key: str | None,
    x_ingest_api_key: str | None,
) -> bool:
    """n8n cron / ingest automation: INGEST_API_KEY or ADMIN_API_KEY."""
    supplied = _supplied_service_key(
        admin_api_key,
        x_admin_api_key,
        ingest_api_key,
        x_ingest_api_key,
    )
    if not supplied:
        return False

    ingest_expected = (settings.ingest_api_key or "").strip()
    admin_expected = resolve_admin_api_key(settings)

    if ingest_expected and constant_time_key_match(supplied, ingest_expected):
        return True
    if admin_expected and constant_time_key_match(supplied, admin_expected):
        return True
    return False


def require_admin_api_key(
    settings: Settings,
    admin_api_key: str | None = None,
    x_admin_api_key: str | None = None,
    ingest_api_key: str | None = None,
    x_ingest_api_key: str | None = None,
) -> None:
    if not _admin_key_matches(
        settings,
        admin_api_key,
        x_admin_api_key,
        ingest_api_key,
        x_ingest_api_key,
    ):
        raise HTTPException(status_code=401, detail="Invalid admin API key")


def require_cron_api_key(
    settings: Settings,
    admin_api_key: str | None = None,
    x_admin_api_key: str | None = None,
    ingest_api_key: str | None = None,
    x_ingest_api_key: str | None = None,
) -> None:
    """Auth for scheduled n8n crons (digest, match batch, review queue, etc.)."""
    if not _cron_key_matches(
        settings,
        admin_api_key,
        x_admin_api_key,
        ingest_api_key,
        x_ingest_api_key,
    ):
        raise HTTPException(status_code=401, detail="Invalid cron API key")
