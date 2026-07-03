"""Seedance (BytePlus ModelArk) video generation — reel/TikTok clips.

Turns the content factory's ``reel_script`` / ``tiktok_script`` posts into
short vertical videos via the Seedance text-to-video API. Fully gated
behind SEEDANCE_API_KEY: when unset the service reports itself disabled
and callers surface a clean 503 instead of attempting a network call.

API shape: ModelArk content-generation tasks
(POST /contents/generations/tasks, then poll the task id).
"""
from __future__ import annotations

import logging
from typing import Any

import httpx

from app.core.config import get_settings

logger = logging.getLogger(__name__)


def seedance_enabled() -> bool:
    settings = get_settings()
    return bool(settings.seedance_api_enabled and settings.seedance_api_key.strip())


def seedance_status() -> dict[str, Any]:
    settings = get_settings()
    return {
        "provider": "seedance",
        "enabled": seedance_enabled(),
        "model": settings.seedance_model,
        "configured_keys": {
            "SEEDANCE_API_KEY": bool(settings.seedance_api_key.strip()),
        },
    }


async def create_video_task(prompt: str, *, duration_s: int = 10) -> dict[str, Any]:
    """Submit a text-to-video generation task; returns {"task_id": ...}.

    Video generation is slow (minutes) — callers store the task id on the
    content post and poll with :func:`get_video_task` later.
    Raises ValueError when the integration is not configured.
    """
    if not seedance_enabled():
        raise ValueError(
            "Seedance integration is not configured. Set SEEDANCE_API_KEY."
        )
    settings = get_settings()
    headers = {
        "Authorization": f"Bearer {settings.seedance_api_key}",
        "Content-Type": "application/json",
    }
    payload = {
        "model": settings.seedance_model,
        "content": [
            {
                "type": "text",
                "text": (
                    f"{prompt} --ratio 9:16 --duration {duration_s}"
                ),
            }
        ],
    }
    url = f"{settings.seedance_base_url.rstrip('/')}/contents/generations/tasks"
    async with httpx.AsyncClient(timeout=30) as client:
        resp = await client.post(url, headers=headers, json=payload)
        if resp.status_code >= 400:
            logger.error("seedance task create failed: %s", resp.text[:300])
            raise ValueError("Seedance video task creation failed.")
        data = resp.json()
        task_id = data.get("id") or data.get("task_id")
        if not task_id:
            raise ValueError("Seedance returned no task id.")
        return {"task_id": str(task_id), "status": data.get("status") or "queued"}


async def get_video_task(task_id: str) -> dict[str, Any]:
    """Poll a generation task; returns status and video_url when done."""
    if not seedance_enabled():
        raise ValueError(
            "Seedance integration is not configured. Set SEEDANCE_API_KEY."
        )
    settings = get_settings()
    headers = {"Authorization": f"Bearer {settings.seedance_api_key}"}
    url = f"{settings.seedance_base_url.rstrip('/')}/contents/generations/tasks/{task_id}"
    async with httpx.AsyncClient(timeout=30) as client:
        resp = await client.get(url, headers=headers)
        if resp.status_code >= 400:
            logger.error("seedance task poll failed: %s", resp.text[:300])
            raise ValueError("Seedance task polling failed.")
        data = resp.json()
        content = data.get("content") or {}
        return {
            "task_id": task_id,
            "status": data.get("status") or "unknown",
            "video_url": content.get("video_url"),
        }
