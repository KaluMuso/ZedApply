"""Model-chain helpers shared by the OpenRouter and Gemini-direct LLM paths.

Production incidents this guards against (Sentry, Nov 2026):
  * Google 404 "models/gemini-2.0-flash is no longer available" (retired model)
  * OpenRouter 429 "google/gemini-2.5-flash is temporarily rate-limited upstream"

Both are *model-scoped* failures: another model on the same provider usually
works, so callers walk an ordered chain (primary + configured fallbacks).
"""
from __future__ import annotations

import logging
from typing import Any

logger = logging.getLogger(__name__)

# Sleep (seconds) before moving on after a 429; kept short — the next model in
# the chain has its own quota, so we only need to avoid a tight loop.
RATE_LIMIT_BACKOFF_SECONDS = (1.0, 3.0, 8.0)

# Models Google/OpenRouter told us are gone; skipped for the process lifetime.
_dead_models: set[str] = set()


def parse_model_list(raw: str | list[str] | None) -> list[str]:
    """'a, b ,,c' -> ['a','b','c'] (order preserved, de-duplicated)."""
    if not raw:
        return []
    items = raw.split(",") if isinstance(raw, str) else list(raw)
    out: list[str] = []
    for item in items:
        name = str(item).strip()
        if name and name not in out:
            out.append(name)
    return out


def build_model_chain(primary: str, fallbacks: str | list[str] | None) -> list[str]:
    """Primary first, then fallbacks, minus duplicates and known-dead models.

    Never returns an empty list: if everything is marked dead the primary is
    retried (the retirement flag may be stale after a config change).
    """
    chain = parse_model_list([primary, *parse_model_list(fallbacks)])
    live = [m for m in chain if m not in _dead_models]
    return live or chain[:1]


def mark_model_dead(model: str) -> None:
    if model and model not in _dead_models:
        logger.error("LLM model %s is unavailable/retired; skipping it until restart", model)
        _dead_models.add(model)


def reset_dead_models_for_tests() -> None:
    _dead_models.clear()


def _status_code(exc: BaseException) -> int | None:
    for attr in ("status_code", "code"):
        value = getattr(exc, attr, None)
        if isinstance(value, int):
            return value
    response = getattr(exc, "response", None)
    code = getattr(response, "status_code", None)
    return code if isinstance(code, int) else None


def is_rate_limited_error(exc: BaseException) -> bool:
    """HTTP 429 / RESOURCE_EXHAUSTED / 'rate-limited upstream'."""
    if _status_code(exc) == 429:
        return True
    text = str(exc)
    low = text.lower()
    return (
        "429" in text
        or "RESOURCE_EXHAUSTED" in text
        or "rate-limited" in low
        or "rate limit" in low
        or "too many requests" in low
    )


def is_model_unavailable_error(exc: BaseException) -> bool:
    """Model retired / not found (Google 404, OpenRouter 404 'No endpoints')."""
    text = str(exc)
    low = text.lower()
    if "no longer available" in low or "no endpoints found" in low:
        return True
    is_404 = _status_code(exc) == 404 or "404" in text or "NOT_FOUND" in text
    return is_404 and ("model" in low)


def is_model_scoped_error(exc: BaseException) -> bool:
    """True when trying the next model in the chain is worthwhile."""
    return is_rate_limited_error(exc) or is_model_unavailable_error(exc)


def rate_limit_sleep_seconds(attempt_index: int) -> float:
    idx = min(max(attempt_index, 0), len(RATE_LIMIT_BACKOFF_SECONDS) - 1)
    return RATE_LIMIT_BACKOFF_SECONDS[idx]


def describe_chain(models: list[str]) -> Any:
    return " -> ".join(models)
