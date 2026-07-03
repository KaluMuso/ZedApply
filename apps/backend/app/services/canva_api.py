"""Canva Connect API integration — branded job-card image generation.

Renders a brand-template autofill (job title, company, salary, deadline)
into a shareable social image for Instagram/Facebook posts. Fully gated
behind CANVA_API_TOKEN + CANVA_BRAND_TEMPLATE_ID: when unset the service
reports itself disabled and callers surface a clean 503 instead of
attempting a network call.

API: https://www.canva.dev/docs/connect/ (autofill + export flow).
"""
from __future__ import annotations

import asyncio
import logging
from typing import Any

import httpx

from app.core.config import get_settings

logger = logging.getLogger(__name__)

CANVA_BASE_URL = "https://api.canva.com/rest/v1"
_POLL_INTERVAL_S = 2.0
_POLL_ATTEMPTS = 15


def canva_enabled() -> bool:
    settings = get_settings()
    return bool(
        settings.canva_api_enabled
        and settings.canva_api_token.strip()
        and settings.canva_brand_template_id.strip()
    )


def canva_status() -> dict[str, Any]:
    settings = get_settings()
    return {
        "provider": "canva",
        "enabled": canva_enabled(),
        "configured_keys": {
            "CANVA_API_TOKEN": bool(settings.canva_api_token.strip()),
            "CANVA_BRAND_TEMPLATE_ID": bool(settings.canva_brand_template_id.strip()),
        },
    }


async def render_job_card(fields: dict[str, str]) -> dict[str, Any]:
    """Autofill the brand template with job fields; return export job info.

    ``fields`` maps template data-field names (e.g. title, company, salary,
    deadline) to values. Returns {"status": "...", "design_id"/"urls": ...}.
    Raises ValueError when the integration is not configured.
    """
    if not canva_enabled():
        raise ValueError(
            "Canva integration is not configured. Set CANVA_API_TOKEN and "
            "CANVA_BRAND_TEMPLATE_ID."
        )
    settings = get_settings()
    headers = {
        "Authorization": f"Bearer {settings.canva_api_token}",
        "Content-Type": "application/json",
    }
    data = {
        "brand_template_id": settings.canva_brand_template_id,
        "data": {
            name: {"type": "text", "text": value}
            for name, value in fields.items()
            if value
        },
    }
    async with httpx.AsyncClient(timeout=30) as client:
        create = await client.post(
            f"{CANVA_BASE_URL}/autofills", headers=headers, json=data
        )
        if create.status_code >= 400:
            logger.error("canva autofill create failed: %s", create.text[:300])
            raise ValueError("Canva autofill request failed.")
        job = create.json().get("job") or {}
        job_id = job.get("id")
        if not job_id:
            raise ValueError("Canva returned no autofill job id.")

        for _ in range(_POLL_ATTEMPTS):
            poll = await client.get(
                f"{CANVA_BASE_URL}/autofills/{job_id}", headers=headers
            )
            if poll.status_code >= 400:
                logger.error("canva autofill poll failed: %s", poll.text[:300])
                raise ValueError("Canva autofill polling failed.")
            job = poll.json().get("job") or {}
            status = job.get("status")
            if status == "success":
                design = (job.get("result") or {}).get("design") or {}
                return {
                    "status": "success",
                    "design_id": design.get("id"),
                    "design_url": (design.get("urls") or {}).get("view_url"),
                }
            if status == "failed":
                raise ValueError("Canva autofill job failed.")
            await asyncio.sleep(_POLL_INTERVAL_S)

    return {"status": "pending", "job_id": job_id}
