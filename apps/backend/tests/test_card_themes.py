"""Themes v2: sector-keyed palette selection, dark variants, themed renders.

Follows the mocking pattern of tests/test_job_card_renderer.py and
tests/test_social_cards.py (MagicMock supabase storage, no network).
"""
from io import BytesIO
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from PIL import Image

from app.services.card_chrome import fetch_company_logo, load_logo_image
from app.services.card_themes import (
    get_card_theme,
    resolve_card_theme,
    theme_key_for,
)
from app.services.job_card_renderer import _render_png, render_job_card_local

_PNG_MAGIC = b"\x89PNG\r\n\x1a\n"


def _tiny_png_bytes() -> bytes:
    buf = BytesIO()
    Image.new("RGBA", (32, 32), (200, 30, 30, 255)).save(buf, format="PNG")
    return buf.getvalue()


class TestThemeSelection:
    @pytest.mark.parametrize(
        ("text", "expected"),
        [
            ("Civil Engineer — Road Construction", "engineering"),
            ("Underground Mining Supervisor", "engineering"),
            ("Software Developer (Backend)", "ict"),
            ("ICT Support Officer", "ict"),
            ("Registered Nurse", "health"),
            ("Medical Laboratory Scientist", "health"),
            ("Senior Accountant", "finance"),
            ("Internal Audit Officer", "finance"),
            ("Secondary School Teacher", "education"),
            ("University Lecturer", "education"),
            ("Sales Representative", "default"),
            ("", "default"),
        ],
    )
    def test_title_keywords(self, text, expected):
        assert theme_key_for(text) == expected

    def test_category_and_sector_also_considered(self):
        assert theme_key_for("Mining", None, "Site Supervisor") == "engineering"
        assert theme_key_for(None, "Finance", "Officer") == "finance"

    def test_engineering_outranks_ict_for_mixed_titles(self):
        # "mining technician" must not resolve via the "tech" keyword.
        assert theme_key_for("Mining Technician") == "engineering"

    def test_resolve_uses_fields(self):
        theme = resolve_card_theme(
            {"category": "New Job", "title": "Registered Nurse"}, dark=False
        )
        assert theme.key == "health"
        assert theme.dark is False

    def test_unknown_key_falls_back_to_default(self):
        assert get_card_theme("nope").key == "default"


class TestDarkVariant:
    def test_explicit_dark_flag_wins(self):
        theme = resolve_card_theme({"title": "Accountant"}, dark=True)
        assert theme.dark is True
        assert theme.key == "finance"
        # Dark background must actually be dark.
        assert sum(theme.background) < 200

    def test_light_and_dark_share_accents(self):
        light = get_card_theme("ict", dark=False)
        dark = get_card_theme("ict", dark=True)
        assert light.accent == dark.accent
        assert light.background != dark.background

    def test_env_setting_selects_dark_by_default(self, monkeypatch):
        from app.core.config import get_settings

        monkeypatch.setenv("SOCIAL_CARD_DARK_MODE", "true")
        get_settings.cache_clear()
        try:
            assert resolve_card_theme({"title": "Teacher"}).dark is True
        finally:
            get_settings.cache_clear()

    def test_env_default_is_light(self):
        assert resolve_card_theme({}).dark is False


class TestThemedRender:
    def test_dark_render_has_dark_background(self):
        png = _render_png(
            {"title": "Accountant", "company": "FNB Zambia"},
            get_card_theme("finance", dark=True),
        )
        assert png[:8] == _PNG_MAGIC
        img = Image.open(BytesIO(png)).convert("RGB")
        assert img.size == (1080, 1080)
        # Outside the 24px glass border inset -> raw background pixel.
        assert sum(img.getpixel((8, 540))) < 200

    def test_light_render_keeps_light_background(self):
        png = _render_png({"title": "Accountant"}, get_card_theme("finance", dark=False))
        img = Image.open(BytesIO(png)).convert("RGB")
        assert sum(img.getpixel((8, 540))) > 600


class TestRenderJobCardLocalThemed:
    @pytest.mark.asyncio
    async def test_returns_design_url_with_mocked_upload(self):
        supabase = MagicMock()
        bucket = MagicMock()
        bucket.get_public_url.return_value = "https://cdn.example/social-cards/t.png"
        supabase.storage.from_.return_value = bucket

        result = await render_job_card_local(
            {"title": "Mine Engineer", "company": "KCM"},
            supabase,
            slug="post-7",
            dark=True,
        )
        assert result["status"] == "success"
        assert result["design_url"] == "https://cdn.example/social-cards/t.png"
        assert result["design_id"].startswith("post-7/")
        bucket.upload.assert_called_once()

    @pytest.mark.asyncio
    async def test_logo_lookup_failure_never_breaks_render(self):
        supabase = MagicMock()
        supabase.table.side_effect = Exception("companies table unavailable")
        bucket = MagicMock()
        bucket.get_public_url.return_value = "https://cdn.example/social-cards/u.png"
        supabase.storage.from_.return_value = bucket

        result = await render_job_card_local(
            {"title": "Nurse", "company": "MoH"}, supabase
        )
        assert result["design_url"].endswith(".png")


class TestFetchCompanyLogo:
    @pytest.mark.asyncio
    async def test_downloads_logo_when_companies_row_matches(self):
        supabase = MagicMock()
        execute = (
            supabase.table.return_value.select.return_value.ilike.return_value
            .limit.return_value.execute
        )
        execute.return_value = MagicMock(
            data=[{"logo_storage_path": "https://cdn.example/logos/fnb.png", "website": None}]
        )

        resp = MagicMock(status_code=200, content=_tiny_png_bytes())
        client = MagicMock()
        client.get = AsyncMock(return_value=resp)
        with patch("app.services.card_chrome.httpx.AsyncClient") as client_cls:
            client_cls.return_value.__aenter__ = AsyncMock(return_value=client)
            client_cls.return_value.__aexit__ = AsyncMock(return_value=False)
            logo = await fetch_company_logo(supabase, "FNB Zambia")
        assert logo is not None
        assert logo.size == (32, 32)

    @pytest.mark.asyncio
    async def test_returns_none_without_match_or_company(self):
        supabase = MagicMock()
        execute = (
            supabase.table.return_value.select.return_value.ilike.return_value
            .limit.return_value.execute
        )
        execute.return_value = MagicMock(data=[])
        assert await fetch_company_logo(supabase, "Ghost Corp") is None
        assert await fetch_company_logo(supabase, None) is None

    def test_load_logo_image_rejects_garbage(self):
        assert load_logo_image(b"not a png") is None
