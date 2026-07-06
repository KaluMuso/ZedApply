"""Tests for the offline Pillow job-card renderer and its generate-asset wiring.

Covers PNG output for structured (job) and generic (content) fields, greedy
wrap + ellipsis truncation, the upload/return shape, and the admin-social
generate-asset local fallback when Canva is not configured.
"""
from unittest.mock import MagicMock, patch

import pytest
from PIL import Image, ImageDraw

from app.services.job_card_renderer import (
    _font,
    _render_png,
    _wrap,
    local_card_status,
    render_job_card_local,
)
from tests.conftest import FakeSupabaseQuery

_PNG_MAGIC = b"\x89PNG\r\n\x1a\n"


def _grant_admin(fake_supabase):
    fake_supabase.set_table(
        "users",
        FakeSupabaseQuery(data=[{"id": "test-user-id", "role": "admin"}]),
    )


def _decode(png: bytes) -> Image.Image:
    from io import BytesIO

    return Image.open(BytesIO(png))


class TestRenderPng:
    def test_structured_job_card_is_1080_png(self):
        png = _render_png(
            {
                "title": "Senior Software Engineer (Backend)",
                "company": "Zambia National Commercial Bank",
                "salary": "K25,000 - K35,000 / month",
                "location": "Lusaka, Zambia",
                "deadline": "18 July 2026",
                "category": "New Job",
            }
        )
        assert png[:8] == _PNG_MAGIC
        img = _decode(png)
        assert img.size == (1080, 1080)

    def test_generic_content_card_renders_body(self):
        png = _render_png(
            {
                "title": "5 CV mistakes costing you interviews",
                "body": "Recruiters spend seconds on each CV. Avoid these errors.",
                "kind": "tip",
            }
        )
        assert png[:8] == _PNG_MAGIC
        assert _decode(png).size == (1080, 1080)

    def test_empty_fields_still_render(self):
        # No title/body/company — must not raise and must produce a valid PNG.
        png = _render_png({})
        assert png[:8] == _PNG_MAGIC

    def test_long_title_with_all_meta_does_not_overflow(self):
        # Worst case: 3-line title + 3 meta rows must still stay above the
        # footer bar. We assert render succeeds and the footer region (bottom
        # 96px inside the 56px pad) contains the green bar, not clipped text.
        png = _render_png(
            {
                "title": "Regional Monitoring, Evaluation and Learning Adviser",
                "company": "A Very Long Organisation Name Ltd",
                "salary": "K40,000 monthly",
                "location": "Copperbelt Province, Zambia",
                "deadline": "31 December 2026",
                "category": "New Job",
            }
        )
        img = _decode(png).convert("RGB")
        # Sample a pixel inside the footer CTA button, left of its centred text
        # — should be brand green (proves the button rendered and no meta row
        # clipped down into it).
        r, g, b = img.getpixel((110, 965))
        assert g > r and g > b  # green-dominant button, not off-white/ink text


class TestSizeVariants:
    _FIELDS = {
        "title": "Senior Software Engineer",
        "company": "Zanaco",
        "salary": "K25,000 - K35,000",
        "location": "Lusaka",
        "deadline": "18 July 2026",
        "category": "New Job",
    }

    def test_portrait_is_1080x1350(self):
        png = _render_png(self._FIELDS, size="portrait")
        assert png[:8] == _PNG_MAGIC
        assert _decode(png).size == (1080, 1350)

    def test_landscape_is_1200x630(self):
        png = _render_png(self._FIELDS, size="landscape")
        assert png[:8] == _PNG_MAGIC
        assert _decode(png).size == (1200, 630)

    def test_unknown_size_falls_back_to_square(self):
        png = _render_png(self._FIELDS, size="banner")
        assert _decode(png).size == (1080, 1080)

    def test_landscape_generic_content_renders(self):
        png = _render_png(
            {"title": "CV tips", "body": "Short and specific.", "kind": "tip"},
            size="landscape",
        )
        assert png[:8] == _PNG_MAGIC


class TestQrEmbedding:
    _FIELDS = {
        "title": "Accountant",
        "company": "FNB",
        "salary": "K18,000",
        "location": "Lusaka",
        "deadline": "20 July 2026",
        "qr_url": "https://zedapply.com/jobs/job-1",
    }

    def test_qr_url_changes_render(self):
        pytest.importorskip("qrcode")
        with_qr = _render_png(dict(self._FIELDS))
        without = _render_png({k: v for k, v in self._FIELDS.items() if k != "qr_url"})
        assert with_qr[:8] == _PNG_MAGIC
        assert with_qr != without
        # The QR tile sits bottom-right: left = 1008-140 = 868, top =
        # 1080-54+8-140 = 894. Sample inside its quiet-zone margin (the
        # 12px pad before the modules start) — must be white.
        img = _decode(with_qr).convert("RGB")
        assert img.getpixel((868 + 6, 894 + 70)) == (255, 255, 255)

    def test_missing_qrcode_lib_skips_silently(self, monkeypatch):
        import sys

        # `sys.modules[name] = None` makes `import qrcode` raise ImportError.
        monkeypatch.setitem(sys.modules, "qrcode", None)
        png = _render_png(dict(self._FIELDS))
        assert png[:8] == _PNG_MAGIC
        assert _decode(png).size == (1080, 1080)

    def test_blank_qr_url_skips(self):
        png = _render_png({**self._FIELDS, "qr_url": "   "})
        assert png[:8] == _PNG_MAGIC


class TestWrap:
    def test_truncates_with_ellipsis_on_overflow(self):
        draw = ImageDraw.Draw(Image.new("RGB", (10, 10)))
        font = _font(False, 30)
        lines = _wrap(
            draw,
            "This is a very long line that certainly will not fit in one row",
            font,
            max_width=200,
            max_lines=1,
        )
        assert len(lines) == 1
        assert lines[0].endswith("…")

    def test_short_text_not_truncated(self):
        draw = ImageDraw.Draw(Image.new("RGB", (10, 10)))
        font = _font(False, 30)
        lines = _wrap(draw, "Short", font, max_width=400, max_lines=2)
        assert lines == ["Short"]


class TestLocalCardStatus:
    def test_always_enabled_no_keys(self):
        status = local_card_status()
        assert status["enabled"] is True
        assert status["provider"] == "local_card_renderer"
        assert status["configured_keys"] == {}


class TestRenderJobCardLocal:
    @pytest.mark.asyncio
    async def test_uploads_and_returns_public_url(self):
        supabase = MagicMock()
        bucket = MagicMock()
        bucket.get_public_url.return_value = "https://cdn.example/social-cards/x.png"
        supabase.storage.from_.return_value = bucket

        result = await render_job_card_local(
            {"title": "Accountant", "company": "FNB Zambia"}, supabase, slug="post-9"
        )

        assert result["status"] == "success"
        assert result["provider"] == "local"
        assert result["design_url"] == "https://cdn.example/social-cards/x.png"
        assert result["design_id"].startswith("post-9/")
        assert result["design_id"].endswith(".png")
        bucket.upload.assert_called_once()
        supabase.storage.from_.assert_called_with("social-cards")

    @pytest.mark.asyncio
    async def test_duplicate_upload_still_returns_url(self):
        supabase = MagicMock()
        bucket = MagicMock()
        bucket.upload.side_effect = Exception("Duplicate resource already exists")
        bucket.get_public_url.return_value = "https://cdn.example/social-cards/y.png"
        supabase.storage.from_.return_value = bucket

        result = await render_job_card_local({"title": "X"}, supabase)
        assert result["design_url"] == "https://cdn.example/social-cards/y.png"


class TestGenerateAssetLocalFallback:
    @patch("app.api.v1.admin_social.canva_enabled", return_value=False)
    def test_falls_back_to_local_when_canva_disabled(
        self, _canva, client, auth_headers, fake_supabase
    ):
        _grant_admin(fake_supabase)
        fake_supabase.set_table(
            "content_posts",
            FakeSupabaseQuery(
                data=[
                    {
                        "id": "post-1",
                        "kind": "cv_tip",
                        "platform": "internal",
                        "title": "5 CV mistakes to avoid",
                        "body": "Keep it short and specific.",
                        "metadata": {},
                        "created_at": "2026-07-04T08:00:00+00:00",
                    }
                ]
            ),
        )
        fake_supabase.storage.from_.return_value.get_public_url.return_value = (
            "https://cdn.example/social-cards/post-1/abc.png"
        )
        resp = client.post(
            "/api/v1/admin/social/content-posts/post-1/generate-asset",
            headers=auth_headers,
        )
        assert resp.status_code == 200
        asset = resp.json()["asset"]
        assert asset["provider"] == "local"
        assert asset["design_url"].endswith(".png")
