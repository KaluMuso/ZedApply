"""Zed CV API entry point."""
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from slowapi import _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded
from starlette.middleware.trustedhost import TrustedHostMiddleware

from app.core.config import get_settings
from app.core.lenco_startup import assert_lenco_production_ready
from app.core.webhook_startup import assert_webhook_secrets_production_ready
from app.core.errors import register_exception_handlers
from app.core.middleware import RequestContextMiddleware
from app.core.rate_limit import limiter
from app.api.v1 import (
    auth,
    jobs,
    matches,
    cv,
    cv_templates,
    webhooks,
    profile,
    subscription,
    cover_letter,
    admin,
    interview_prep,
    bwana_interview_routes,
    bwana,
    admin_bwana,
    me,
    contact,
    stats,
    legal,
    preferences,
    users,
    tenders,
    business_profile,
    student_verification,
    admin_student_verifications,
    apprenticeships,
    internships,
    placements,
    companies,
    institutions,
    institution_portal,
    universities,
    student_profile,
    procurement_sources,
    admin_companies,
    admin_tenders,
    tier_config_routes,
    faqs_routes,
    whatsapp_scraper_webhook,
    analytics,
    employers,
    employer_jobs,
    employer_shortlist,
    employer_cohorts,
    notifications,
    boosters,
    match_cards,
    intake,
)

TRUSTED_HOSTS = [
    "api.zedapply.com",
    "*.zedapply.com",
    "localhost",
    "127.0.0.1",
    "zedcv-backend",
]


def create_app() -> FastAPI:
    """Build the FastAPI application (middleware, routes, handlers)."""
    settings = get_settings()
    assert_lenco_production_ready(settings)
    assert_webhook_secrets_production_ready(settings)
    docs_url = "/docs" if settings.debug else None
    redoc_url = "/redoc" if settings.debug else None
    openapi_url = "/openapi.json" if settings.debug else None

    application = FastAPI(
        title=settings.app_name,
        version=settings.app_version,
        docs_url=docs_url,
        redoc_url=redoc_url,
        openapi_url=openapi_url,
    )
    application.state.limiter = limiter
    application.add_exception_handler(
        RateLimitExceeded, _rate_limit_exceeded_handler
    )
    register_exception_handlers(application)

    application.add_middleware(
        CORSMiddleware,
        allow_origins=[
            "http://localhost:3000",
            "https://www.zedapply.com",
            "https://zedapply.com",
            "https://staging.zedapply.com",
            "https://www.zedcv.com",
            "https://zedcv.com",
            "https://zed-cv.vercel.app",
            "https://zedcv.vercel.app",
        ],
        allow_origin_regex=(
            # Vercel preview URLs: zed-<hash>-… (current project) and zed-cv-<hash>-… (legacy)
            r"https://zed(?:-cv)?-[a-z0-9-]+-vergeo-projects\.vercel\.app"
        ),
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    application.add_middleware(RequestContextMiddleware)
    application.add_middleware(
        TrustedHostMiddleware,
        allowed_hosts=TRUSTED_HOSTS,
    )

    application.include_router(auth.router, prefix="/api/v1")
    application.include_router(jobs.router, prefix="/api/v1")
    application.include_router(apprenticeships.router, prefix="/api/v1")
    application.include_router(internships.router, prefix="/api/v1")
    application.include_router(placements.router, prefix="/api/v1")
    application.include_router(tenders.router, prefix="/api/v1")
    application.include_router(business_profile.router, prefix="/api/v1")
    application.include_router(student_verification.router, prefix="/api/v1")
    application.include_router(admin_student_verifications.router, prefix="/api/v1")
    application.include_router(companies.router, prefix="/api/v1")
    # institution_portal (/institutions/me/*) MUST be included before
    # institutions (/institutions/{id}) so GET /institutions/me resolves to the
    # portal instead of the public /{institution_id} lookup with id="me".
    application.include_router(institution_portal.router, prefix="/api/v1")
    application.include_router(institutions.router, prefix="/api/v1")
    application.include_router(universities.router, prefix="/api/v1")
    application.include_router(student_profile.router, prefix="/api/v1")
    application.include_router(procurement_sources.router, prefix="/api/v1")
    application.include_router(admin_companies.router, prefix="/api/v1")
    application.include_router(admin_tenders.router, prefix="/api/v1")
    from app.api.v1 import job_cover_letter

    application.include_router(job_cover_letter.router, prefix="/api/v1")
    application.include_router(matches.router, prefix="/api/v1")
    # Forwardable match cards (viral share + referral attribution).
    application.include_router(match_cards.router, prefix="/api/v1")
    from app.api.v1 import match_cover_letter

    application.include_router(match_cover_letter.router, prefix="/api/v1")
    from app.api.v1 import push

    application.include_router(push.router, prefix="/api/v1")
    application.include_router(cv.router, prefix="/api/v1")
    application.include_router(cv_templates.router, prefix="/api/v1")
    application.include_router(profile.router, prefix="/api/v1")
    application.include_router(subscription.router, prefix="/api/v1")
    application.include_router(boosters.router, prefix="/api/v1")
    application.include_router(cover_letter.router, prefix="/api/v1")
    from app.api.v1 import (
        admin_companies_export,
        admin_automation,
        admin_growth,
        admin_ingest,
        admin_institutions,
        admin_notifications,
        admin_ops,
        admin_referrals,
        admin_review_jobs,
        admin_review_jobs_bulk,
        admin_review_jobs_approve,
        admin_scrape,
        admin_seo,
        admin_skills,
        admin_social,
        admin_whatsapp,
        growth_automation,
        referrals,
    )

    application.include_router(admin.router, prefix="/api/v1")
    application.include_router(admin_skills.router, prefix="/api/v1")
    application.include_router(admin_companies_export.router, prefix="/api/v1")
    application.include_router(admin_ingest.router, prefix="/api/v1")
    application.include_router(admin_automation.router, prefix="/api/v1")
    application.include_router(admin_growth.router, prefix="/api/v1")
    # Cron endpoints for the growth/content n8n workflows (mounted after
    # admin_growth; /insights lives there — see growth_automation.py).
    application.include_router(growth_automation.router, prefix="/api/v1")
    application.include_router(admin_institutions.router, prefix="/api/v1")
    application.include_router(admin_notifications.router, prefix="/api/v1")
    # n8n ops error-alert sink (hourly-deduped WhatsApp operator alerts).
    application.include_router(admin_ops.router, prefix="/api/v1")
    application.include_router(admin_whatsapp.router, prefix="/api/v1")
    application.include_router(admin_referrals.router, prefix="/api/v1")
    application.include_router(referrals.router, prefix="/api/v1")
    application.include_router(admin_review_jobs.router, prefix="/api/v1")
    application.include_router(admin_review_jobs_bulk.router, prefix="/api/v1")
    application.include_router(admin_review_jobs_approve.router, prefix="/api/v1")
    application.include_router(admin_scrape.router, prefix="/api/v1/admin/scrape-targets", tags=["Admin Scrape Targets"])
    application.include_router(admin_seo.router, prefix="/api/v1")
    application.include_router(admin_social.router, prefix="/api/v1")
    application.include_router(interview_prep.router, prefix="/api/v1")
    application.include_router(bwana_interview_routes.router, prefix="/api/v1")
    application.include_router(bwana.router, prefix="/api/v1")
    application.include_router(admin_bwana.router, prefix="/api/v1")
    application.include_router(me.router, prefix="/api/v1")
    application.include_router(contact.router, prefix="/api/v1")
    application.include_router(stats.router, prefix="/api/v1")
    application.include_router(preferences.router, prefix="/api/v1")
    application.include_router(users.router, prefix="/api/v1")
    application.include_router(notifications.router, prefix="/api/v1")
    application.include_router(employers.router, prefix="/api/v1")
    application.include_router(employer_jobs.router, prefix="/api/v1")
    application.include_router(employer_shortlist.router, prefix="/api/v1")
    application.include_router(employer_cohorts.router, prefix="/api/v1")
    application.include_router(webhooks.router, prefix="/api/v1")
    application.include_router(intake.router, prefix="/api/v1")
    application.include_router(
        whatsapp_scraper_webhook.router, prefix="/api/v1"
    )
    application.include_router(analytics.router, prefix="/api/v1")
    application.include_router(legal.public_router, prefix="/api/v1")
    application.include_router(legal.admin_router, prefix="/api/v1")
    application.include_router(tier_config_routes.public_router, prefix="/api/v1")
    application.include_router(tier_config_routes.admin_router, prefix="/api/v1")
    application.include_router(tier_config_routes.admin_tiers_router, prefix="/api/v1")
    application.include_router(faqs_routes.public_router, prefix="/api/v1")
    application.include_router(faqs_routes.admin_router, prefix="/api/v1")
    from app.api.v1 import health, unsubscribe

    application.include_router(health.router, prefix="/api/v1")
    application.include_router(unsubscribe.router, prefix="/api/v1")

    @application.on_event("startup")
    async def bootstrap_waha_session() -> None:
        """Ensure WAHA has a WORKING session before users hit /auth/otp/request."""
        import asyncio
        import logging
        from app.services.whatsapp import ensure_session_started

        async def _bootstrap() -> None:
            log = logging.getLogger(__name__)
            try:
                ok = await ensure_session_started("default", timeout_seconds=45)
                if ok:
                    log.info("WAHA session bootstrap: default session is WORKING")
                else:
                    log.warning(
                        "WAHA session bootstrap: default session did not reach "
                        "WORKING within 45s. OTP delivery will fail with 503 "
                        "until session is started manually (POST /api/sessions/start)."
                    )
            except Exception as e:
                log.warning(
                    "WAHA session bootstrap raised non-fatal error: %s", e
                )

        asyncio.create_task(_bootstrap())

        from app.services.whatsapp_scraper import bootstrap_scrape_channels

        asyncio.create_task(bootstrap_scrape_channels())

        from app.core.deps import get_supabase
        from app.services.notification_queue.health_monitor import run_waha_health_check
        from app.services.notification_queue.processor import process_pending_notifications

        async def _notification_queue_loop() -> None:
            log = logging.getLogger(__name__)
            while True:
                try:
                    counts = await process_pending_notifications(
                        get_supabase(), limit=50
                    )
                    if any(counts.values()):
                        log.info("notification queue drain: %s", counts)
                except Exception as exc:
                    log.warning("notification queue loop error: %s", exc)
                await asyncio.sleep(60)

        async def _waha_health_loop() -> None:
            log = logging.getLogger(__name__)
            await asyncio.sleep(30)
            while True:
                try:
                    result = await run_waha_health_check(get_supabase())
                    if not result.get("is_healthy"):
                        log.warning("WAHA health check unhealthy: %s", result)
                except Exception as exc:
                    log.warning("WAHA health loop error: %s", exc)
                await asyncio.sleep(300)

        asyncio.create_task(_notification_queue_loop())
        # Local dev instances (DEBUG=true) share the prod Supabase but can't
        # reach http://waha:3000, so their checks write false "unreachable"
        # snapshots and page the admin. Only prod runs the health loop.
        if settings.debug:
            logging.getLogger(__name__).info(
                "WAHA health loop disabled (DEBUG=true)"
            )
        else:
            asyncio.create_task(_waha_health_loop())

        try:
            from app.core.deps import get_supabase
            from app.services.tender_ingestion import cleanup_zombie_tender_ingestion_runs

            cleanup_zombie_tender_ingestion_runs(get_supabase())
        except Exception as exc:
            log = logging.getLogger(__name__)
            log.warning("tender_ingestion_runs zombie cleanup skipped: %s", exc)

        try:
            from app.core.deps import get_supabase
            from app.services.force_scrape import cleanup_zombie_scrape_runs

            cleanup_zombie_scrape_runs(get_supabase())
        except Exception as exc:
            log = logging.getLogger(__name__)
            log.warning("scrape_target_runs zombie cleanup skipped: %s", exc)

    if settings.debug:

        @application.get("/api/v1/test-error")
        async def test_error() -> None:
            raise RuntimeError("deliberate test error")

    return application


# ── Observability: Sentry (no-op if SENTRY_DSN is empty) ──
_settings = get_settings()
if _settings.sentry_dsn:
    import sentry_sdk
    from app.core.sentry_redaction import before_send as _sentry_before_send

    sentry_sdk.init(
        dsn=_settings.sentry_dsn,
        environment=_settings.sentry_environment,
        traces_sample_rate=0.1,
        send_default_pii=False,
        before_send=_sentry_before_send,
    )

app = create_app()


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(
        "main:app",
        host="0.0.0.0",
        port=8000,
        reload=_settings.debug,
    )
