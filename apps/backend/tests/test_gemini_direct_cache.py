"""ai_cache layer on gemini_direct.generate_json (batch_extract)."""
from unittest.mock import MagicMock, patch

import pytest

from app.services.gemini_direct import generate_json
from tests.test_track4b import MemorySupabase


def _mock_gemini_client(payload: str):
    response = MagicMock()
    response.text = payload
    response.usage_metadata = None
    client = MagicMock()

    async def _generate(**_kwargs):
        return response

    client.aio.models.generate_content = MagicMock(side_effect=_generate)
    return client


class TestBatchExtractCache:
    @pytest.mark.asyncio
    async def test_result_cached_and_second_call_skips_llm(self):
        supabase = MemorySupabase({"ai_cache": []})
        client = _mock_gemini_client('{"jobs": [{"title": "Analyst"}]}')

        with (
            patch("app.core.deps.get_supabase", return_value=supabase),
            patch("app.services.gemini_direct._get_client", return_value=client),
        ):
            first = await generate_json("PAGE TEXT", feature="scrape_targets")
            second = await generate_json("PAGE TEXT", feature="scrape_targets")

        assert first == {"jobs": [{"title": "Analyst"}]}
        assert second == first
        # LLM called exactly once; second call served from ai_cache.
        assert client.aio.models.generate_content.call_count == 1
        rows = supabase.rows("ai_cache")
        assert len(rows) == 1
        assert rows[0]["cache_type"] == "batch_extract"
        assert rows[0]["cache_key"].startswith("batch_extract:scrape_targets:")

    @pytest.mark.asyncio
    async def test_different_prompt_misses_cache(self):
        supabase = MemorySupabase({"ai_cache": []})
        client = _mock_gemini_client('{"jobs": []}')

        with (
            patch("app.core.deps.get_supabase", return_value=supabase),
            patch("app.services.gemini_direct._get_client", return_value=client),
        ):
            await generate_json("PAGE A", feature="scrape_targets")
            await generate_json("PAGE B", feature="scrape_targets")

        assert client.aio.models.generate_content.call_count == 2
        assert len(supabase.rows("ai_cache")) == 2

    @pytest.mark.asyncio
    async def test_use_cache_false_bypasses_cache(self):
        supabase = MemorySupabase({"ai_cache": []})
        client = _mock_gemini_client('{"jobs": []}')

        with (
            patch("app.core.deps.get_supabase", return_value=supabase),
            patch("app.services.gemini_direct._get_client", return_value=client),
        ):
            await generate_json("PAGE TEXT", feature="x", use_cache=False)
            await generate_json("PAGE TEXT", feature="x", use_cache=False)

        assert client.aio.models.generate_content.call_count == 2
        assert supabase.rows("ai_cache") == []

    @pytest.mark.asyncio
    async def test_cache_backend_failure_still_returns_result(self):
        client = _mock_gemini_client('{"ok": true}')

        def _boom():
            raise RuntimeError("supabase down")

        with (
            patch("app.core.deps.get_supabase", side_effect=_boom),
            patch("app.services.gemini_direct._get_client", return_value=client),
        ):
            result = await generate_json("PAGE TEXT", feature="scrape_targets")

        assert result == {"ok": True}
