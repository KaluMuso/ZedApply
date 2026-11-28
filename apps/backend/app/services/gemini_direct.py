"""Direct Google AI Studio (Gemini) for batch/cron LLM workloads.

User-facing flows (CV parse, cover letter, CV generator) stay on OpenRouter.
"""
from __future__ import annotations

import hashlib
import json
import asyncio
import logging
import re
from functools import lru_cache
from typing import Any

import sentry_sdk
from google import genai
from google.genai import types

from app.core.config import get_settings
from app.lib.llm_json import (
    build_json_schema_response_format,
    is_response_format_rejected,
    repair_llm_json,
)
from app.lib.llm_fallback import (
    build_model_chain,
    is_model_scoped_error,
    is_model_unavailable_error,
    mark_model_dead,
    rate_limit_sleep_seconds,
)
from app.services.llm_provider_health import record_llm_provider_status

logger = logging.getLogger(__name__)



def gemini_model_chain() -> list[str]:
    """Configured direct-Gemini model first, then fallbacks (config.py)."""
    settings = get_settings()
    return build_model_chain(
        settings.gemini_batch_model, settings.gemini_batch_model_fallbacks
    )


async def _generate_content_with_fallback(
    client: Any, *, contents: str, config: Any
) -> tuple[Any, str]:
    """generate_content over the model chain.

    429 -> short backoff then next model; 404/retired -> mark dead, next model.
    Any other error (schema, auth, 5xx) raises immediately. Returns
    (response, model_used).
    """
    chain = gemini_model_chain()
    for idx, model in enumerate(chain):
        try:
            response = await client.aio.models.generate_content(
                model=model, contents=contents, config=config
            )
            return response, model
        except Exception as exc:
            if idx + 1 >= len(chain) or not is_model_scoped_error(exc):
                raise
            if is_model_unavailable_error(exc):
                mark_model_dead(model)
            else:
                await asyncio.sleep(rate_limit_sleep_seconds(idx))
            logger.warning(
                "gemini_direct model %s failed (%s); trying %s", model, exc, chain[idx + 1]
            )
    raise RuntimeError("empty gemini model chain")  # pragma: no cover


class QuotaExhaustedError(Exception):
    """Gemini free-tier daily quota or rate limit exhausted."""


class GeminiDirectNotConfiguredError(Exception):
    """GEMINI_API_KEY missing or empty."""


def _is_quota_error(exc: BaseException) -> bool:
    text = str(exc)
    return (
        "RESOURCE_EXHAUSTED" in text
        or "429" in text
        or "quota" in text.lower()
        or ("rate" in text.lower() and "limit" in text.lower())
    )


def _is_server_error(exc: BaseException) -> bool:
    text = str(exc)
    return any(code in text for code in ("500", "502", "503", "504", "INTERNAL"))


def should_fallback_to_openrouter(exc: BaseException) -> bool:
    """True when a realtime caller should retry via OpenRouter."""
    return isinstance(exc, QuotaExhaustedError) or _is_quota_error(exc) or _is_server_error(exc)


@lru_cache(maxsize=1)
def _get_client() -> genai.Client:
    settings = get_settings()
    key = settings.gemini_api_key.strip()
    if not key:
        raise GeminiDirectNotConfiguredError("GEMINI_API_KEY is not configured")
    return genai.Client(api_key=key)


def _tag_provider_gemini_direct() -> None:
    sentry_sdk.set_tag("provider", "gemini_direct")


def _batch_cache_key(
    prompt: str,
    schema: dict[str, Any] | None,
    feature: str,
) -> tuple[str, str]:
    """Cache key over the full extraction input (prompt + schema).

    The prompt embeds the scraped page/PDF text, so identical content hits
    the cache while any content change produces a fresh key.
    """
    payload = prompt + "\x00" + json.dumps(schema or {}, sort_keys=True)
    input_hash = hashlib.sha256(payload.encode("utf-8")).hexdigest()
    return f"batch_extract:{feature}:{get_settings().gemini_batch_model}:{input_hash}", input_hash


def _batch_cache_get(cache_key: str) -> dict[str, Any] | None:
    """Best-effort ai_cache lookup — any error means a real LLM call."""
    try:
        from app.core.deps import get_supabase

        rows = (
            get_supabase()
            .table("ai_cache")
            .select("result")
            .eq("cache_key", cache_key)
            .limit(1)
            .execute()
        )
        if rows.data and isinstance(rows.data[0].get("result"), dict):
            return rows.data[0]["result"]
    except Exception:
        return None
    return None


def _batch_cache_put(
    cache_key: str, input_hash: str, result: dict[str, Any], model: str | None = None
) -> None:
    """Best-effort ai_cache write so re-runs over unchanged pages/PDFs
    don't re-bill the LLM. Never raises into the extraction path."""
    try:
        from app.core.deps import get_supabase
        from app.schemas.db_enums import CacheType, validate_cache_type

        get_supabase().table("ai_cache").insert(
            {
                "cache_key": cache_key,
                "cache_type": validate_cache_type(CacheType.batch_extract.value),
                "input_hash": input_hash,
                "result": result,
                "model": model or get_settings().gemini_batch_model,
            }
        ).execute()
    except Exception as exc:
        logger.warning("ai_cache insert failed (cache_type=batch_extract): %s", exc)


def _parse_json_response(text: str | None) -> dict[str, Any]:
    if not text or not str(text).strip():
        raise ValueError("empty LLM response")
    raw = str(text).strip()
    if raw.startswith("```"):
        raw = raw.removeprefix("```json").removeprefix("```").strip()
        if raw.endswith("```"):
            raw = raw[:-3].strip()
    parsed = json.loads(raw)
    if not isinstance(parsed, dict):
        raise ValueError("expected JSON object")
    return parsed


def _gemini_schema_to_json_schema(schema: dict[str, Any]) -> dict[str, Any]:
    """Convert Gemini-style schema (uppercase type names) to standard JSON Schema."""
    out: dict[str, Any] = {}
    for key, value in schema.items():
        if key == "type" and isinstance(value, str):
            out[key] = value.lower()
        elif key == "properties" and isinstance(value, dict):
            out[key] = {k: _gemini_schema_to_json_schema(v) for k, v in value.items()}
        elif key == "items" and isinstance(value, dict):
            out[key] = _gemini_schema_to_json_schema(value)
        else:
            out[key] = value
    return out


def _coerce_json_object(content: str, schema: dict[str, Any] | None) -> dict[str, Any]:
    """Parse fallback output tolerantly: strict → repaired → top-level-array wrap."""
    try:
        return _parse_json_response(content)
    except ValueError:
        pass
    repaired = repair_llm_json(content)
    if repaired is not None:
        return repaired
    # Models sometimes return a bare array; wrap it when the schema has a
    # single wrapping property (e.g. {"tenders": [...]}).
    if schema:
        props = list((schema.get("properties") or {}).keys())
        if len(props) == 1:
            match = re.search(r"\[[\s\S]*\]", content)
            if match:
                try:
                    parsed = json.loads(match.group(0))
                    if isinstance(parsed, list):
                        return {props[0]: parsed}
                except json.JSONDecodeError:
                    pass
    raise ValueError("expected JSON object")


async def _openrouter_create_with_fallback(client: Any, **kwargs: Any) -> Any:
    """AsyncOpenAI chat completion over settings.llm_model + llm_model_fallbacks."""
    settings = get_settings()
    chain = build_model_chain(settings.llm_model, settings.llm_model_fallbacks)
    for idx, model in enumerate(chain):
        try:
            return await client.chat.completions.create(model=model, **kwargs)
        except Exception as exc:
            if idx + 1 >= len(chain) or not is_model_scoped_error(exc):
                raise
            if is_model_unavailable_error(exc):
                mark_model_dead(model)
            else:
                await asyncio.sleep(rate_limit_sleep_seconds(idx))
    raise RuntimeError("empty openrouter model chain")  # pragma: no cover


async def _fallback_openrouter_json(
    prompt: str,
    max_tokens: int,
    feature: str,
    schema: dict[str, Any] | None = None,
) -> dict[str, Any]:
    from openai import AsyncOpenAI
    settings = get_settings()
    if not settings.openrouter_api_key.strip():
        raise QuotaExhaustedError("Gemini direct quota exhausted, and OpenRouter not configured")

    # Cheap and fast model on OpenRouter since it's for background scraping
    model = settings.llm_model
    strict_prompt = (
        prompt
        + "\n\nIMPORTANT: Respond with ONLY a single valid JSON object "
        "(not a bare array, no markdown fences)."
    )

    try:
        client = AsyncOpenAI(
            api_key=settings.openrouter_api_key,
            base_url=settings.openrouter_base_url,
        )

        async def _create(response_format: dict[str, Any]):
            return await _openrouter_create_with_fallback(
                client,
                messages=[{"role": "user", "content": strict_prompt}],
                response_format=response_format,
                max_tokens=max_tokens,
            )

        if schema is not None:
            response_format = build_json_schema_response_format(
                name=feature or "structured_output",
                schema=_gemini_schema_to_json_schema(schema),
            )
            try:
                response = await _create(response_format)
            except Exception as exc:
                if not is_response_format_rejected(exc):
                    raise
                logger.info("OpenRouter rejected json_schema format, retrying with json_object")
                response = await _create({"type": "json_object"})
        else:
            response = await _create({"type": "json_object"})

        content = response.choices[0].message.content or "{}"
        sentry_sdk.add_breadcrumb(
            category="llm",
            message=f"openrouter_fallback.{feature}",
            level="info",
            data={"provider": "openrouter", "model": model},
        )
        return _coerce_json_object(content, schema)
    except Exception as exc:
        logger.warning("OpenRouter fallback failed: %s", exc)
        raise QuotaExhaustedError(f"Gemini quota exhausted and OpenRouter fallback failed: {exc}") from exc


async def generate_json(
    prompt: str,
    *,
    schema: dict[str, Any] | None = None,
    max_tokens: int = 4096,
    feature: str = "unknown",
    use_cache: bool = True,
) -> dict[str, Any]:
    """Structured JSON via Gemini direct API, with OpenRouter fallback.

    Results are cached in ai_cache keyed on the full prompt+schema hash, so
    batch pipelines re-running over unchanged pages/PDFs don't re-bill the
    LLM (CLAUDE.md: AI calls go through the cache layer).
    """
    cache_key = ""
    input_hash = ""
    if use_cache:
        cache_key, input_hash = _batch_cache_key(prompt, schema, feature)
        cached = _batch_cache_get(cache_key)
        if cached is not None:
            sentry_sdk.add_breadcrumb(
                category="llm",
                message=f"gemini_direct.{feature}",
                level="info",
                data={"provider": "ai_cache", "cache_hit": True},
            )
            return cached

    settings = get_settings()
    if not settings.gemini_api_key.strip():
        logger.warning("GEMINI_API_KEY missing, bypassing directly to OpenRouter fallback")
        result = await _fallback_openrouter_json(prompt, max_tokens, feature, schema)
        if use_cache:
            _batch_cache_put(cache_key, input_hash, result)
        return result

    client = _get_client()
    config = types.GenerateContentConfig(
        max_output_tokens=max_tokens,
        response_mime_type="application/json",
    )
    if schema is not None:
        config.response_schema = schema

    _tag_provider_gemini_direct()
    try:
        response, used_model = await _generate_content_with_fallback(
            client, contents=prompt, config=config
        )
        usage = response.usage_metadata
        token_count = (
            int(usage.total_token_count)
            if usage is not None and usage.total_token_count is not None
            else 0
        )
        sentry_sdk.add_breadcrumb(
            category="llm",
            message=f"gemini_direct.{feature}",
            level="info",
            data={"provider": "gemini_direct", "tokens": token_count},
        )
        record_llm_provider_status("gemini_direct", "ok")
        result = _parse_json_response(response.text)
        if use_cache:
            _batch_cache_put(cache_key, input_hash, result, used_model)
        return result
    except Exception as exc:
        if _is_quota_error(exc) or is_model_scoped_error(exc):
            record_llm_provider_status("gemini_direct", "quota_exhausted")
            logger.info("Gemini direct quota exhausted (%s), falling back to OpenRouter", exc)
            result = await _fallback_openrouter_json(prompt, max_tokens, feature, schema)
            if use_cache:
                _batch_cache_put(cache_key, input_hash, result)
            return result

        record_llm_provider_status("gemini_direct", "error")
        logger.warning("gemini_direct.%s failed: %s", feature, exc)
        raise


async def _fallback_openrouter_text(prompt: str, max_tokens: int, feature: str) -> str:
    from openai import AsyncOpenAI
    settings = get_settings()
    if not settings.openrouter_api_key.strip():
        raise QuotaExhaustedError("Gemini direct quota exhausted, and OpenRouter not configured")
        
    model = settings.llm_model

    try:
        client = AsyncOpenAI(
            api_key=settings.openrouter_api_key,
            base_url=settings.openrouter_base_url,
        )
        response = await _openrouter_create_with_fallback(
            client,
            messages=[{"role": "user", "content": prompt}],
            max_tokens=max_tokens,
        )
        content = response.choices[0].message.content or ""
        return content.strip()
    except Exception as exc:
        logger.warning("OpenRouter fallback text failed: %s", exc)
        raise QuotaExhaustedError(f"Gemini quota exhausted and OpenRouter fallback failed: {exc}") from exc


async def generate_text(
    prompt: str,
    *,
    max_tokens: int = 1024,
    feature: str = "unknown",
) -> str:
    """Plain-text completion via Gemini direct (e.g. Bwana chat), with OpenRouter fallback."""
    settings = get_settings()
    if not settings.gemini_api_key.strip():
        logger.warning("GEMINI_API_KEY missing, bypassing directly to OpenRouter fallback")
        return await _fallback_openrouter_text(prompt, max_tokens, feature)

    client = _get_client()
    config = types.GenerateContentConfig(max_output_tokens=max_tokens)
    _tag_provider_gemini_direct()
    try:
        response, used_model = await _generate_content_with_fallback(
            client, contents=prompt, config=config
        )
        text = (response.text or "").strip()
        if not text:
            raise ValueError("empty LLM response")
        usage = response.usage_metadata
        token_count = (
            int(usage.total_token_count)
            if usage is not None and usage.total_token_count is not None
            else 0
        )
        sentry_sdk.add_breadcrumb(
            category="llm",
            message=f"gemini_direct.{feature}",
            level="info",
            data={"provider": "gemini_direct", "tokens": token_count},
        )
        record_llm_provider_status("gemini_direct", "ok")
        return text
    except Exception as exc:
        if _is_quota_error(exc) or is_model_scoped_error(exc):
            record_llm_provider_status("gemini_direct", "quota_exhausted")
            logger.info("Gemini direct quota exhausted (%s), falling back to OpenRouter", exc)
            return await _fallback_openrouter_text(prompt, max_tokens, feature)
            
        record_llm_provider_status("gemini_direct", "error")
        logger.warning("gemini_direct.%s text failed: %s", feature, exc)
        raise

