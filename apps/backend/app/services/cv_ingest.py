"""F6: server-side CV ingestion for the WhatsApp/email intake flow.

The web upload route (`/cv/upload`) is user-authenticated and stays the
canonical path. This module is the equivalent pipeline for CVs that arrive
*without* a user session — forwarded by n8n from a dedicated inbox or a
WhatsApp document — keyed to an existing user resolved by the intake route.

It deliberately reuses the same lower-level services as the upload route
(`cv_parser`, `embedding`, `skill_resolver`, `batch_matching`, ...). The
small filename-safety and ai_cache helpers are mirrored locally (rather than
imported from the route module) to avoid a circular import and to keep the
revenue-critical upload route untouched; they are intentional copies of the
canonical versions in `app/api/v1/cv.py`.
"""
from __future__ import annotations

import hashlib
import logging
import re
import uuid
from typing import Any

from fastapi.concurrency import run_in_threadpool

from app.core.config import get_settings
from app.services.batch_matching import run_on_demand_match_for_user
from app.services.cv_parser import extract_text_from_file, parse_cv_with_llm
from app.services.cv_vision_parser import (
    is_vision_parse_empty,
    parse_cv_via_vision,
    vision_parsed_to_raw_text,
)
from app.services.embedding import generate_embedding
from app.services.embedding_inputs import build_cv_embedding_text, cv_task_type
from app.services.matching import fetch_delivered_match_rows
from app.services.match_congrats import congrats_matches_from_rows
from app.services.preferences_auto_populate import auto_populate_from_cv
from app.services.skill_resolver import resolve_skill_ids

logger = logging.getLogger(__name__)

ALLOWED_TYPES = {
    "application/pdf": "pdf",
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document": "docx",
    "image/jpeg": "jpg",
    "image/png": "png",
}
MAX_FILE_SIZE = 5 * 1024 * 1024
_MIN_TEXT_LEN = 50
_REVEAL_TOP_N = 3

_FILENAME_SAFE_RE = re.compile(r"[^A-Za-z0-9._-]")


def _safe_filename(name: str) -> str:
    """Mirror of cv.py::_safe_filename — strip traversal/oddballs."""
    cleaned = _FILENAME_SAFE_RE.sub("_", name).lstrip(".")[:200]
    return cleaned or f"cv-{uuid.uuid4().hex}"


def _cache_get(supabase, cache_key: str):
    try:
        rows = (
            supabase.table("ai_cache")
            .select("result")
            .eq("cache_key", cache_key)
            .limit(1)
            .execute()
        )
        if rows.data:
            return rows.data[0].get("result")
    except Exception:
        return None
    return None


def _cache_put(supabase, cache_key: str, cache_type: str, input_hash: str, result, model: str) -> None:
    from app.schemas.db_enums import validate_cache_type

    try:
        supabase.table("ai_cache").insert(
            {
                "cache_key": cache_key,
                "cache_type": validate_cache_type(cache_type),
                "input_hash": input_hash,
                "result": result,
                "model": model,
            }
        ).execute()
    except Exception as e:
        logger.warning("ai_cache insert failed (cache_type=%s): %s", cache_type, e)


def _is_rate_limited(err: Exception) -> bool:
    msg = str(err).lower()
    return "busy" in msg or "rate" in msg or "temporarily" in msg


async def ingest_cv_file(
    *,
    user_id: str,
    file_bytes: bytes,
    content_type: str,
    filename: str | None,
    supabase,
) -> dict[str, Any]:
    """Parse → embed → store → resolve skills → match for an inbound CV.

    Returns a status dict. Possible `status` values:
      matched | unsupported_type | too_large | no_text | busy | failed

    On success returns cv_id, parsed_skills, and top_matches (congrats shape).
    Best-effort throughout: skill resolution, preferences and matching are
    isolated so a hiccup in one doesn't lose the stored CV.
    """
    file_type = ALLOWED_TYPES.get(content_type or "")
    if not file_type:
        return {"status": "unsupported_type"}
    if not file_bytes:
        return {"status": "no_text"}
    if len(file_bytes) > MAX_FILE_SIZE:
        return {"status": "too_large"}

    try:
        raw_text = await extract_text_from_file(file_bytes, file_type)
    except ValueError:
        return {"status": "failed"}

    extracted_len = len(raw_text.strip())
    vision_parsed: dict | None = None
    settings = get_settings()
    if file_type == "pdf" and extracted_len < _MIN_TEXT_LEN and settings.cv_vision_ocr_enabled:
        try:
            candidate = await parse_cv_via_vision(file_bytes)
            if not is_vision_parse_empty(candidate):
                vision_parsed = candidate
                raw_text = vision_parsed_to_raw_text(candidate)
                extracted_len = len(raw_text.strip())
        except Exception:
            logger.warning("intake vision fallback failed", exc_info=True)

    if not raw_text or extracted_len < _MIN_TEXT_LEN:
        return {"status": "no_text"}

    text_hash = hashlib.sha256(raw_text[:10000].encode("utf-8")).hexdigest()
    parse_cache_key = f"cv_parse:{settings.llm_model}:{text_hash}"
    embed_cache_key = (
        f"embedding:{settings.embedding_model}:{settings.embedding_dimensions}:{text_hash}"
    )

    parsed = vision_parsed if vision_parsed is not None else _cache_get(supabase, parse_cache_key)
    if parsed is None:
        try:
            parsed = await parse_cv_with_llm(raw_text)
        except ValueError as e:
            if _is_rate_limited(e):
                return {"status": "busy"}
            return {"status": "failed"}
        _cache_put(supabase, parse_cache_key, "cv_parse", text_hash, parsed, settings.llm_model)

    embedding = _cache_get(supabase, embed_cache_key)
    if embedding is None:
        try:
            embedding = await generate_embedding(
                build_cv_embedding_text(raw_text), task_type=cv_task_type()
            )
        except ValueError as e:
            if _is_rate_limited(e):
                return {"status": "busy"}
            return {"status": "failed"}
        _cache_put(supabase, embed_cache_key, "embedding", text_hash, embedding, settings.embedding_model)

    storage_path = f"cvs/{user_id}/{_safe_filename(filename or '')}"
    try:
        await run_in_threadpool(
            supabase.storage.from_("documents").upload,
            storage_path,
            file_bytes,
            {"content-type": content_type, "upsert": "true"},
        )
    except Exception:
        logger.warning("intake storage upload failed for user=%s", user_id, exc_info=True)
        return {"status": "failed"}

    supabase.table("cvs").update({"is_primary": False}).eq("user_id", user_id).eq(
        "is_primary", True
    ).execute()
    result = (
        supabase.table("cvs")
        .insert(
            {
                "user_id": user_id,
                "file_url": storage_path,
                "file_type": file_type,
                "raw_text": raw_text[:10000],
                "parsed_data": parsed,
                "embedding": embedding,
                "parsing_confidence": parsed.get("confidence", 0),
                "is_primary": True,
            }
        )
        .execute()
    )
    if not result.data:
        return {"status": "failed"}
    cv_id = result.data[0]["id"]

    parsed_skills = parsed.get("skills", []) or []
    if parsed_skills:
        try:
            skill_ids = await resolve_skill_ids(
                parsed_skills, supabase=supabase, source="cv_intake", user_id=user_id
            )
            if skill_ids:
                supabase.table("user_skills").upsert(
                    [
                        {"user_id": user_id, "skill_id": sid, "source": "cv_parse"}
                        for sid in skill_ids
                    ],
                    on_conflict="user_id,skill_id",
                    ignore_duplicates=True,
                ).execute()
        except Exception:
            logger.warning("intake skill resolve failed user=%s", user_id, exc_info=True)

    # Light profile fill from parsed fields (no extra LLM call).
    profile_update = {
        field: parsed[field]
        for field in ("full_name", "email", "location")
        if parsed.get(field)
    }
    if parsed.get("years_experience") is not None:
        profile_update["years_experience"] = parsed["years_experience"]
    if profile_update:
        try:
            supabase.table("users").update(profile_update).eq("id", user_id).execute()
        except Exception:
            logger.warning("intake profile update failed user=%s", user_id, exc_info=True)

    try:
        await auto_populate_from_cv(user_id, parsed, supabase=supabase)
    except Exception:
        logger.warning("intake prefs auto-populate failed user=%s", user_id, exc_info=True)

    top_matches: list[dict] = []
    try:
        await run_on_demand_match_for_user(user_id, cv_id, supabase)
        rows = await fetch_delivered_match_rows(
            user_id, supabase, min_score=50.0, limit=_REVEAL_TOP_N
        )
        top_matches = congrats_matches_from_rows(rows)
    except Exception:
        logger.warning("intake matching failed user=%s cv=%s", user_id, cv_id, exc_info=True)

    return {
        "status": "matched",
        "cv_id": cv_id,
        "parsed_skills": parsed_skills,
        "top_matches": top_matches,
    }
