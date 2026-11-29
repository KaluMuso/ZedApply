"""Model fallback (429 / retired-model 404), config defaults, Jina 422, apply_source."""
from __future__ import annotations

import re
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

import httpx
import pytest
from openai import RateLimitError

from app.lib import llm_fallback
from app.lib.llm_fallback import (
    build_model_chain,
    is_model_unavailable_error,
    is_rate_limited_error,
    parse_model_list,
    reset_dead_models_for_tests,
)
from app.lib.retry import create_chat_completion_with_retries, reset_llm_circuit_for_tests

GOOGLE_404 = (
    "404 NOT_FOUND. This model models/gemini-2.0-flash is no longer available "
    "to new users. Please update your code to use models/gemini-3.8-flash"
)
OPENROUTER_429 = "google/gemini-2.5-flash is temporarily rate-limited upstream"


@pytest.fixture(autouse=True)
def _reset():
    reset_dead_models_for_tests()
    reset_llm_circuit_for_tests()
    yield
    reset_dead_models_for_tests()
    reset_llm_circuit_for_tests()


def _rate_limit_error() -> RateLimitError:
    return RateLimitError(OPENROUTER_429, response=MagicMock(status_code=429), body=None)


# ── config / classification ────────────────────────────────────────────


def test_config_defaults_use_current_gemini_model():
    from app.core.config import Settings

    fields = Settings.model_fields
    assert fields["gemini_batch_model"].default == "gemini-3.8-flash"
    assert "gemini-2.0" not in fields["gemini_batch_model_fallbacks"].default
    assert "gemini-2.0" not in fields["llm_model_fallbacks"].default


def test_parse_and_chain_dedupe():
    assert parse_model_list(" a, b ,,a,c") == ["a", "b", "c"]
    assert build_model_chain("a", "a,b") == ["a", "b"]


def test_dead_model_is_skipped_in_chain():
    llm_fallback.mark_model_dead("a")
    assert build_model_chain("a", "b") == ["b"]
    llm_fallback.mark_model_dead("b")
    assert build_model_chain("a", "b") == ["a"]  # never empty


def test_error_classification():
    assert is_model_unavailable_error(Exception(GOOGLE_404))
    assert not is_model_unavailable_error(Exception("404 page not found for url"))
    assert is_rate_limited_error(_rate_limit_error())
    assert is_rate_limited_error(Exception("429 RESOURCE_EXHAUSTED"))
    assert not is_rate_limited_error(Exception("boom"))


# ── OpenRouter path ────────────────────────────────────────────────────


def test_openrouter_429_falls_back_to_next_model():
    client = MagicMock()
    ok = MagicMock()
    client.chat.completions.create = MagicMock(side_effect=[_rate_limit_error(), ok])
    from app.core.config import get_settings

    get_settings().llm_model_fallbacks = "fallback/model"
    with patch("app.lib.retry.time.sleep") as sleep:
        out = create_chat_completion_with_retries(
            client, log_prefix="t", model="primary/model", messages=[]
        )
    assert out is ok
    models = [c.kwargs["model"] for c in client.chat.completions.create.call_args_list]
    assert models == ["primary/model", "fallback/model"]
    sleep.assert_called()


def test_openrouter_404_marks_model_dead_and_falls_back():
    client = MagicMock()
    ok = MagicMock()
    client.chat.completions.create = MagicMock(side_effect=[Exception(GOOGLE_404), ok])
    from app.core.config import get_settings

    get_settings().llm_model_fallbacks = "fallback/model"
    out = create_chat_completion_with_retries(
        client, log_prefix="t", model="primary/model", messages=[]
    )
    assert out is ok
    assert build_model_chain("primary/model", "fallback/model") == ["fallback/model"]


def test_openrouter_non_model_error_is_not_swallowed():
    client = MagicMock()
    client.chat.completions.create = MagicMock(side_effect=ValueError("bad schema"))
    from app.core.config import get_settings

    get_settings().llm_model_fallbacks = "fallback/model"
    with pytest.raises(ValueError):
        create_chat_completion_with_retries(
            client, log_prefix="t", model="primary/model", messages=[]
        )
    assert client.chat.completions.create.call_count == 1


# ── Gemini direct ──────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_gemini_direct_retired_model_404_uses_fallback_model():
    from app.services import gemini_direct

    ok = MagicMock(text='{"tenders": []}', usage_metadata=None)
    generate = AsyncMock(side_effect=[Exception(GOOGLE_404), ok])
    client = MagicMock()
    client.aio.models.generate_content = generate
    settings = MagicMock(
        gemini_api_key="k",
        gemini_batch_model="gemini-3.8-flash",
        gemini_batch_model_fallbacks="gemini-2.5-flash",
    )
    with patch.object(gemini_direct, "get_settings", return_value=settings), patch.object(
        gemini_direct, "_get_client", return_value=client
    ):
        result = await gemini_direct.generate_json("p", use_cache=False, feature="t")
    assert result == {"tenders": []}
    used = [c.kwargs["model"] for c in generate.call_args_list]
    assert used == ["gemini-3.8-flash", "gemini-2.5-flash"]


@pytest.mark.asyncio
async def test_gemini_direct_all_models_404_falls_back_to_openrouter():
    from app.services import gemini_direct

    client = MagicMock()
    client.aio.models.generate_content = AsyncMock(side_effect=Exception(GOOGLE_404))
    settings = MagicMock(
        gemini_api_key="k",
        gemini_batch_model="gemini-3.8-flash",
        gemini_batch_model_fallbacks="",
    )
    with patch.object(gemini_direct, "get_settings", return_value=settings), patch.object(
        gemini_direct, "_get_client", return_value=client
    ), patch.object(
        gemini_direct,
        "_fallback_openrouter_json",
        new=AsyncMock(return_value={"tenders": [1]}),
    ) as or_fb:
        result = await gemini_direct.generate_json("p", use_cache=False, feature="t")
    assert result == {"tenders": [1]}
    or_fb.assert_awaited_once()


# ── Jina 422 ───────────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_jina_422_falls_back_to_lenient_direct_fetch():
    from app.services import tender_link_scraper as tls

    req = httpx.Request("GET", "https://r.jina.ai/x")
    jina_err = httpx.HTTPStatusError(
        "422 Unprocessable Entity", request=req, response=httpx.Response(422, request=req)
    )

    async def fake_get(url: str, timeout: float):
        if "r.jina.ai" in url:
            raise jina_err
        raise httpx.ConnectError("direct blocked")

    page = "<html>" + "opportunity " * 100 + "</html>"
    with patch.object(tls, "http_get", side_effect=fake_get), patch.object(
        tls, "lenient_direct_fetch", new=AsyncMock(return_value=page)
    ):
        html, err = await tls.fetch_source_html("https://zambiabreweriesplc.com/opportunities")
    assert err is None and html == page


@pytest.mark.asyncio
async def test_jina_422_and_lenient_fail_returns_error_string_not_exception():
    from app.services import tender_link_scraper as tls

    req = httpx.Request("GET", "https://r.jina.ai/x")
    jina_err = httpx.HTTPStatusError(
        "422 Unprocessable Entity", request=req, response=httpx.Response(422, request=req)
    )
    with patch.object(tls, "http_get", side_effect=jina_err), patch.object(
        tls, "lenient_direct_fetch", new=AsyncMock(return_value="")
    ):
        html, err = await tls.fetch_source_html("https://zambiabreweriesplc.com/opportunities")
    assert html == "" and "422" in (err or "")


# ── Scrape target failure state ────────────────────────────────────────


@pytest.mark.asyncio
async def test_trigger_records_per_target_error_state():
    from app.services import target_scraper
    from app.services.scrape_target_status import TargetScrapeError

    sb = MagicMock()
    sb.table.return_value.select.return_value.eq.return_value.execute.return_value.data = [
        {
            "id": "t1",
            "company_name": "Zambian Breweries",
            "url": "https://zambiabreweriesplc.com/opportunities",
            "target_type": "jobs",
            "cron_interval_hours": 72,
            "last_scraped_at": None,
            "consecutive_failures": 2,
        }
    ]
    with patch.object(
        target_scraper,
        "fetch_and_extract_jobs",
        new=AsyncMock(side_effect=TargetScrapeError("jina 422")),
    ):
        out = await target_scraper.trigger_scrape_targets(sb)
    assert out["results"][0]["error"] == "scrape_failed"
    patches = [
        c.args[0] for c in sb.table.return_value.update.call_args_list if c.args
    ]
    err = next(p for p in patches if p.get("last_status") == "error")
    assert err["consecutive_failures"] == 3 and "jina 422" in err["last_error"]


# ── apply_source constraint ────────────────────────────────────────────


def test_migration_190_allows_every_apply_source_the_code_writes():
    root = Path(__file__).resolve().parents[3] / "infra/supabase/migrations"
    # The newest migration that (re)defines jobs_apply_source_check wins.
    latest = sorted(
        f for f in root.glob("*.sql") if "ADD CONSTRAINT jobs_apply_source_check" in f.read_text()
    )[-1]
    sql = latest.read_text()
    allowed = set(re.findall(r"'([a-z_]+)'", sql.split("CHECK", 1)[1]))
    code = Path(__file__).resolve().parents[1] / "app"
    written: set[str] = set()
    for f in code.rglob("*.py"):
        text = f.read_text()
        written |= set(re.findall(r"apply_source[\"']?\]?\s*(?:=|or)\s*[\"']([a-z_]+)[\"']", text))
        written |= set(re.findall(r"apply_source=[\"']([a-z_]+)[\"']", text))
    assert written, "expected to find apply_source writers"
    assert written <= allowed, written - allowed
