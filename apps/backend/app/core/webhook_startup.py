"""Fail-fast webhook secret checks for production deployments."""
from __future__ import annotations

from app.core.config import Settings


def _is_production_deploy(settings: Settings) -> bool:
    """Match lenco_startup: production Lenco env implies a live payment deploy."""
    return (settings.lenco_environment or "").strip().lower() == "production"


def assert_webhook_secrets_production_ready(settings: Settings) -> None:
    """Refuse startup when production webhook secrets are missing.

    Mirrors lenco_startup.assert_lenco_production_ready: sandbox/dev may run
    with unset secrets (routes log a warning and accept unauthenticated
    traffic); production must fail loud at boot.
    """
    if not _is_production_deploy(settings):
        return

    assert settings.waha_webhook_secret, (
        "Refusing to start: WAHA_WEBHOOK_SECRET must be set in production"
    )
    assert settings.whatsapp_scraper_webhook_token, (
        "Refusing to start: WHATSAPP_SCRAPER_WEBHOOK_TOKEN must be set in production"
    )
