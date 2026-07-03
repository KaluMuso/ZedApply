"""Gemini direct batch LLM routing and OpenRouter fallback."""
from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from app.services.deep_enrich import (
    DEEP_ENRICH_JSON_SCHEMA,
    DeepEnrichRole,
    _call_deep_enrich_llm,
)
from app.services.gemini_direct import QuotaExhaustedError


def test_deep_enrich_json_schema_has_array_items():
    jobs_prop = DEEP_ENRICH_JSON_SCHEMA["properties"]["jobs"]
    assert jobs_prop["type"] == "array"
    assert "items" in jobs_prop
    assert jobs_prop["items"]["type"] == "object"


@pytest.mark.asyncio
async def test_deep_enrich_gemini_quota_exhausted_fallback():
    """429/quota on Gemini direct should call OpenRouter for deep_enrich."""
    mock_settings = MagicMock()
    mock_settings.llm_provider_batch = "gemini_direct"
    mock_settings.gemini_api_key = "gk-test"
    mock_settings.openrouter_api_key = "or-test"
    mock_settings.openrouter_base_url = "https://openrouter.ai/api/v1"
    mock_settings.llm_model = "google/gemini-2.5-flash"

    role = DeepEnrichRole.model_validate(
        {
            "title": "Engineer",
            "description_md": "## Role\n\n" + ("detail " * 8),
            "skills_required": ["a", "b", "c", "d", "e"],
        }
    )

    with patch("app.services.deep_enrich.get_settings", return_value=mock_settings):
        with patch(
            "app.services.deep_enrich.generate_json",
            new_callable=AsyncMock,
            side_effect=QuotaExhaustedError("quota"),
        ):
            with patch(
                "app.services.deep_enrich._call_deep_enrich_llm_openrouter",
                return_value=[role],
            ) as mock_openrouter:
                with patch("app.services.deep_enrich.OpenAI"):
                    roles = await _call_deep_enrich_llm("page text " * 20)

    assert len(roles) == 1
    assert roles[0].title == "Engineer"
    mock_openrouter.assert_called_once()


@pytest.mark.asyncio
async def test_deep_enrich_gemini_schema_error_does_not_fallback_to_openrouter():
    mock_settings = MagicMock()
    mock_settings.llm_provider_batch = "gemini_direct"
    mock_settings.gemini_api_key = "gk-test"
    mock_settings.openrouter_api_key = "or-test"

    with patch("app.services.deep_enrich.get_settings", return_value=mock_settings):
        with patch(
            "app.services.deep_enrich.generate_json",
            new_callable=AsyncMock,
            side_effect=ValueError("schema"),
        ):
            with patch(
                "app.services.deep_enrich._call_deep_enrich_llm_openrouter",
            ) as mock_openrouter:
                with pytest.raises(ValueError, match="gemini_direct failed"):
                    await _call_deep_enrich_llm("page text " * 20)
                mock_openrouter.assert_not_called()


@pytest.mark.asyncio
async def test_generate_json_quota_raises():
    from app.services import gemini_direct

    mock_settings = MagicMock()
    mock_settings.gemini_api_key = "gk-test"

    with patch("app.services.gemini_direct.get_settings", return_value=mock_settings):
        with patch("app.services.gemini_direct._get_client") as mock_client_factory:
            mock_client = MagicMock()
            mock_client_factory.return_value = mock_client
            mock_client.aio.models.generate_content = AsyncMock(
                side_effect=Exception("429 RESOURCE_EXHAUSTED")
            )
            with pytest.raises(QuotaExhaustedError):
                await gemini_direct.generate_json("hi", feature="test")


def test_gemini_schema_converted_to_json_schema():
    from app.services.gemini_direct import _gemini_schema_to_json_schema

    gemini_schema = {
        "type": "OBJECT",
        "properties": {
            "tenders": {
                "type": "ARRAY",
                "items": {
                    "type": "OBJECT",
                    "properties": {"Title": {"type": "STRING", "description": "d"}},
                    "required": ["Title"],
                },
            }
        },
        "required": ["tenders"],
    }
    converted = _gemini_schema_to_json_schema(gemini_schema)
    assert converted["type"] == "object"
    tenders = converted["properties"]["tenders"]
    assert tenders["type"] == "array"
    assert tenders["items"]["type"] == "object"
    assert tenders["items"]["properties"]["Title"] == {"type": "string", "description": "d"}
    assert converted["required"] == ["tenders"]


def test_coerce_json_object_wraps_bare_array():
    """OpenRouter fallback previously died with 'expected JSON object' on bare arrays."""
    from app.services.gemini_direct import _coerce_json_object

    schema = {"type": "OBJECT", "properties": {"tenders": {"type": "ARRAY"}}}
    result = _coerce_json_object('[{"Title": "T1"}, {"Title": "T2"}]', schema)
    assert result == {"tenders": [{"Title": "T1"}, {"Title": "T2"}]}


def test_coerce_json_object_strips_fences_and_repairs():
    from app.services.gemini_direct import _coerce_json_object

    assert _coerce_json_object('```json\n{"a": 1}\n```', None) == {"a": 1}
    assert _coerce_json_object('{"a": [1, 2,]}', None) == {"a": [1, 2]}


def test_coerce_json_object_raises_on_garbage():
    from app.services.gemini_direct import _coerce_json_object

    with pytest.raises(ValueError):
        _coerce_json_object("not json at all", None)
