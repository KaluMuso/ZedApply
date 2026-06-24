"""Company logo URL resolution."""
from unittest.mock import MagicMock

from app.services.company_logo import favicon_fallback_url, resolve_company_logo_url


class TestFaviconFallback:
    def test_builds_google_favicon_url(self):
        url = favicon_fallback_url("https://www.zanaco.co.zm/careers")
        assert url is not None
        assert "zanaco.co.zm" in url

    def test_adds_scheme_when_missing(self):
        url = favicon_fallback_url("stanbic.co.zm")
        assert url is not None
        assert "stanbic.co.zm" in url

    def test_empty_website_returns_none(self):
        assert favicon_fallback_url(None) is None
        assert favicon_fallback_url("") is None


class TestResolveCompanyLogoUrl:
    def test_absolute_storage_path(self):
        assert (
            resolve_company_logo_url(
                logo_storage_path="https://cdn.example.com/logo.png",
                website=None,
            )
            == "https://cdn.example.com/logo.png"
        )

    def test_bucket_path_uses_public_url(self):
        supabase = MagicMock()
        supabase.storage.from_.return_value.get_public_url.return_value = (
            "https://proj.supabase.co/storage/v1/object/public/company-logos/acme/logo.png"
        )
        url = resolve_company_logo_url(
            logo_storage_path="acme/logo.png",
            website="https://acme.com",
            supabase=supabase,
        )
        assert "company-logos" in (url or "")
        supabase.storage.from_.assert_called_with("company-logos")

    def test_falls_back_to_favicon_when_no_logo(self):
        url = resolve_company_logo_url(
            logo_storage_path=None,
            website="https://fnbzambia.co.zm",
        )
        assert url is not None
        assert "fnbzambia.co.zm" in url
