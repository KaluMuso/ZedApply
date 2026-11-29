"""Application configuration from environment variables."""
from functools import lru_cache
from typing import Literal, Self

from pydantic import field_validator, model_validator
from pydantic_settings import BaseSettings

from app.core.phone import normalize_zambian_e164_phone


class Settings(BaseSettings):
    app_name: str = "Zed CV API"
    app_version: str = "0.1.0"
    debug: bool = False

    # Supabase
    supabase_url: str
    supabase_key: str  # service_role key for backend
    # Reuse one Supabase client per process (fast). false = legacy per-request client.
    supabase_reuse_client: bool = True
    # Idle keep-alive for Supabase HTTP connections; keep below Oracle NAT idle timeout.
    supabase_keepalive_seconds: float = 15.0

    # AI: Embeddings (Google Gemini)
    # gemini-embedding-001 is the current modern model (native 3072 dim,
    # supports Matryoshka truncation via outputDimensionality). The older
    # text-embedding-004 was retired from v1beta in 2026-05; do not set
    # EMBEDDING_MODEL to text-embedding-* on production.
    # Optional when EMBEDDING_VIA_OPENROUTER=true (OpenRouter-only embed path).
    gemini_api_key: str = ""
    embedding_model: str = "gemini-embedding-001"
    embedding_dimensions: int = 768
    # When True, embed via OpenRouter (google/gemini-embedding-001). Use when
    # direct Google AI Studio project is PERMISSION_DENIED but OpenRouter works.
    embedding_via_openrouter: bool = False
    # Matching-quality upgrade (#10): structured job embedding text (title +
    # required skills + location) and asymmetric taskType (RETRIEVAL_DOCUMENT
    # for jobs, RETRIEVAL_QUERY for CVs). OFF reproduces the legacy
    # "<title> <company> <description>" / untyped behaviour byte-for-byte.
    # ACTIVATED 2026-07-08: on a fresh deploy, run scripts/reembed_corpus.py
    # immediately so existing (untyped) embeddings are rebuilt to match — old +
    # new embeddings must not mix. Set STRUCTURED_EMBEDDING_INPUT=false to revert.
    structured_embedding_input: bool = True

    # AI: LLM via OpenRouter
    # OpenRouter model slug. `google/gemini-2.0-flash-001` was retired 2026-06-01.
    # Override via LLM_MODEL in .env after `docker compose up --force-recreate`.
    openrouter_api_key: str = ""
    openrouter_base_url: str = "https://openrouter.ai/api/v1"
    llm_model: str = "google/gemini-2.5-flash"
    # Ordered, comma-separated OpenRouter fallbacks tried when llm_model is
    # 429-rate-limited or 404/retired (env: LLM_MODEL_FALLBACKS).
    llm_model_fallbacks: str = "google/gemini-2.5-flash-lite,openai/gpt-4o-mini"
    # Bwana Interview model; empty = use llm_model (env: BWANA_INTERVIEW_MODEL).
    bwana_interview_model: str = ""
    # Direct Google AI Studio model for batch/cron JSON extraction (tender and
    # job scraping, deep enrich). Default is the id Google's own 404 names.
    # Env: GEMINI_BATCH_MODEL; fallbacks: GEMINI_BATCH_MODEL_FALLBACKS.
    gemini_batch_model: str = "gemini-3.8-flash"
    gemini_batch_model_fallbacks: str = "gemini-2.5-flash"
    # PR V: paid-tier premium model for tailored CV + match cover letter.
    # Routed via `is_premium_tier=True` in cv_generator.generate_tailored_cv_for_match
    # and match_cover_letter.generate_match_cover_letter. Free tier keeps using
    # llm_model. Override via LLM_MODEL_PREMIUM env var.
    # Default `google/gemini-2.5-pro` because it's the strongest Gemini Pro
    # slug on OpenRouter at the time of PR V; if 2.5-pro is sunset, only
    # this string needs to change.
    llm_model_premium: str = "google/gemini-2.5-pro"
    # Batch/cron LLM (deep_enrich, ingest enrichment): gemini_direct uses
    # GEMINI_API_KEY (AI Studio free tier); openrouter forces OpenRouter only.
    llm_provider_batch: Literal["gemini_direct", "openrouter"] = "gemini_direct"
    # Image-scanned PDF fallback: render pages → Gemini vision (OpenRouter).
    cv_vision_ocr_enabled: bool = True
    # Global daily AI budget guards (0 = disabled). Checked against
    # llm_usage_log.cost_usd / token sums before each provider call.
    # USD aligns with OpenRouter/Gemini billing; use token cap as a
    # secondary ceiling when you prefer not to estimate spend.
    llm_daily_spend_cap_usd: float = 0.0
    llm_daily_token_cap: int = 0

    # Payments
    dpo_pay_company_token: str = ""
    dpo_pay_service_type: str = ""
    dpo_pay_api_url: str = "https://secure.3gdirectpay.com/API/v6/"
    # Future-proofing for if/when DPO adds HMAC-signed webhooks (header
    # `x-dpo-signature` or similar). Empty by default = HMAC verification
    # is disabled and we rely on CompanyToken verification + DPO's
    # verifyToken callback for authenticity. See dpo_webhook.py.
    dpo_pay_webhook_secret: str = ""
    lenco_api_key: str = ""
    lenco_public_key: str = ""
    # sandbox | production — production triggers fail-fast checks in main.py.
    lenco_environment: str = "sandbox"
    # When True (default), POST /webhooks/lenco rejects unsigned payloads.
    # Sandbox may set False for local testing; production MUST stay True.
    lenco_verify_signatures: bool = True
    # Precomputed sha256(LENCO_API_KEY).hexdigest() — Lenco's webhook HMAC key.
    # Empty in sandbox/dev; required in production (see lenco_production_smoke_test.md).
    lenco_webhook_secret: str = ""
    # Default to v2 sandbox so a fresh dev env points at the right URL. Prod
    # overrides via .env on OCI. Lenco v2 deprecates the v1 path; the email
    # received 2026-05-12 only ships v2 sandbox URLs.
    lenco_api_url: str = "https://sandbox.lenco.co/access/v2"

    # WhatsApp (WAHA)
    waha_api_url: str = "http://localhost:3001"
    waha_api_key: str = ""
    # Shared secret WAHA sends back as `X-Webhook-Token` on every webhook
    # delivery (configure under WAHA's `webhooks[*].customHeaders`). When
    # set, /webhooks/whatsapp rejects deliveries without a matching token
    # via constant-time compare. When empty, the route logs a warning and
    # accepts unauthenticated traffic — dev/test ergonomic, but every
    # deployed environment MUST set this env var. Without it, anyone with
    # the public URL can forge match-digest sends, enumerate phones, or
    # (with channel ingest on) inject jobs.
    waha_webhook_secret: str = ""

    # WhatsApp channel ingest (Slice F).
    # When `whatsapp_jobs_ingest_enabled` is True and a webhook message's
    # chatId/from contains `whatsapp_channel_jobs_id`, the message body is
    # routed to job_extractor.py (Gemini structured output) instead of the
    # user-command handler. The extracted JobCreate is fed through the same
    # ingest pipeline as the n8n scraper. Default OFF so the feature can be
    # A/B'd against real channel traffic before flipping it on.
    # The ID format is `<id>@newsletter` for WhatsApp channels; we match by
    # substring so the env var can be set to either the full chatId or just
    # the numeric prefix.
    whatsapp_channel_jobs_id: str = ""
    whatsapp_jobs_ingest_enabled: bool = False

    # Tenders found by scrape targets (target_type=tenders) go live right away,
    # marked authenticity_status='unverified' (shown with an "Unverified"
    # badge). Set SCRAPED_TENDERS_AUTO_PUBLISH=false to hide them again
    # (is_active=false) until an admin publishes them.
    scraped_tenders_auto_publish: bool = True

    # Track 4c: multi-channel WhatsApp job scraper (separate webhook from OTP).
    whatsapp_scrape_channels: str = ""
    whatsapp_scraper_webhook_token: str = ""
    openrouter_vision_model: str = "google/gemini-2.5-flash"
    waha_session_name: str = "default"
    # Admin ops alerts (review queue backlog → WhatsApp via WAHA).
    enable_admin_whatsapp_alerts: bool = True
    # Operator WhatsApp for ops alerts (+260XXXXXXXXX). Empty disables them.
    admin_alert_phone: str = ""
    # Bwana chat escalation (defaults to admin_alert_phone).
    bwana_escalation_phone: str = ""
    # n8n "ZedApply - Bwana Chat Pipeline" production webhook URL.
    # When empty, FAQ/escalate/LLM run in-process on the backend.
    bwana_n8n_webhook_url: str = ""

    # Auth
    jwt_secret: str
    jwt_algorithm: str = "HS256"
    jwt_expire_minutes: int = 1440

    # Matching. Recalibrated with migration 178 (skills 25 / experience 10 +
    # sem_score >= 10 gate): the old 50 threshold belonged to the inflated
    # point economy where 83% of matches were 50-60 junk; under the honest
    # economy the genuine matches land ~45-53 (measured 2026-07-06), so 45
    # keeps quality bars while not emptying the feed. Raise as deep-enrich
    # fills job skills (skills now carry more weight).
    min_match_score: float = 45.0

    # Scraper / Ingest
    # Shared secret in JSON body of POST /api/v1/jobs/ingest.
    # n8n's "Zambia Job Scraper" workflow includes this as `api_key`.
    # Leave empty in dev to disable the ingest endpoint entirely.
    ingest_api_key: str = ""
    # n8n cron endpoints (daily digest, review-queue). When empty, falls back
    # to ingest_api_key so one shared secret can protect all service routes.
    admin_api_key: str = ""
    # Comma-separated list of aggregator/cross-listing domains to filter
    # at the /ingest boundary. The scraper sometimes pulls in jobs that
    # were originally listed elsewhere (e.g. a Zambian-tagged role on
    # zimbojobs.com that points its apply_url at a Zimbabwean board);
    # those are noise for our matching. Comma-separated rather than a
    # list because pydantic-settings does not parse list[str] from env
    # vars without a JSON wrapper. Matched substring-style against both
    # apply_url and source_url, case-insensitive.
    aggregator_domains_blacklist: str = "zimbojobs.com,zimworx.com,zimworx.co.zw"
    # After n8n ingest: fire-and-forget deep-enrich tick (LLM per job).
    # Set false when n8n "Deep Enrich After Ingest" runs the same tick (avoids duplicate work).
    post_ingest_deep_enrich_enabled: bool = True
    # Cap jobs processed per ingest batch (was hardcoded up to 80).
    post_ingest_deep_enrich_max_limit: int = 15
    # Post-ingest tick: sequential one-job-at-a-time delay (seconds).
    post_ingest_deep_enrich_inter_job_delay_sec: float = 1.0
    # Cron/manual tick delay (seconds). 0 = no delay between jobs.
    deep_enrich_inter_job_delay_sec: float = 0.0

    # OTP
    otp_cooldown_seconds: int = 60
    max_otp_attempts: int = 5
    # OTP code is N decimal digits, generated with secrets.randbelow(10).
    # Changing this is a schema-friendly change but invalidates any
    # already-issued unverified codes the moment the new build deploys.
    otp_code_length: int = 6
    otp_expire_minutes: int = 5
    # Default OTP channel per tier (email | whatsapp | both). Owner-tunable via
    # OTP_DEFAULT_CHANNEL_FREE / OTP_DEFAULT_CHANNEL_PAID without a deploy of code.
    otp_default_channel_free: str = "email"
    otp_default_channel_paid: str = "whatsapp"
    # Max seconds to wait for the WhatsApp OTP leg before falling back.
    otp_whatsapp_timeout_seconds: float = 30.0
    # Refresh JWT TTL. Bumped/lowered here without touching auth.py.
    refresh_token_expire_days: int = 90
    # Length of a paid subscription cycle in days. Drives DPO + Lenco
    # webhook upgrade flows. Used twice in webhooks.py so kept here to
    # avoid drift between providers.
    subscription_period_days: int = 30
    # Days before current_period_end to email a paid-user renewal reminder.
    subscription_renewal_reminder_days: int = 3
    # Highest job index a user can reply with on WhatsApp ("reply 1-5").
    # Aligned with send_match_digest which renders the top 5 matches.
    whatsapp_reply_max_index: int = 5

    # Superadmin phone (initial bootstrap)
    superadmin_phone: str = ""

    # Email (Resend) — sender must use a domain verified in Resend (vergeo.company).
    resend_api_key: str = ""
    resend_from_email: str = "ZedApply <info@vergeo.company>"
    # Optional separate sender for ops/admin alert emails (WAHA down, etc.).
    # Empty -> falls back to resend_from_email. Must be a Resend-verified domain.
    admin_alert_from_email: str = ""
    # Published Resend template alias/id for daily match digests ({{{USER_NAME}}}, etc.).
    resend_daily_digest_template_id: str = "daily-job-matches"
    # Inbox the /contact form delivers to (task #65). Set CONTACT_EMAIL in the
    # deploy env. Empty disables the /contact relay and WAHA-down email alerts.
    contact_email: str = ""
    app_url: str = "https://zedapply.com"
    # Public base URL of THIS backend (used to build the sponsored-ad
    # click-tracking redirect that a push notification opens).
    public_api_url: str = "https://api.zedapply.com"

    # Google Search Console (read-only service account for indexation monitoring).
    # JSON key contents as a single-line env var. Add the service account email
    # as a Full user in GSC for the property matching GSC_SITE_URL.
    gsc_service_account_json: str = ""
    gsc_site_url: str = "https://www.zedapply.com/"

    # Web Push (VAPID) — private key on OCI; public key on Vercel (NEXT_PUBLIC_*).
    vapid_private_key: str = ""
    vapid_public_key: str = ""
    # Set VAPID_CLAIMS_EMAIL in the deploy env. Empty keeps web push disabled.
    vapid_claims_email: str = ""

    # Observability (Sentry)
    # If sentry_dsn is empty, Sentry init is a no-op. Set in prod env only.
    sentry_dsn: str = ""
    sentry_environment: str = "production"

    # Growth automation (Wave 2+)
    whatsapp_publish_channel_id: str = ""
    whatsapp_channel_publish_enabled: bool = False
    # Attach the branded card image (as a WAHA image message + caption) to
    # WhatsApp channel posts. Off falls back to text-only.
    whatsapp_channel_image_enabled: bool = True
    facebook_group_webhook_url: str = ""
    retention_engine_enabled: bool = True
    weekly_growth_loop_enabled: bool = True
    behavioral_content_auto_publish: bool = True
    content_factory_daily_limit: int = 10
    # Days-before-closing on which to post a deadline warning. Each (job, day)
    # is posted at most once (dedup via channel_publish_log), so the every-5-min
    # auto-publish cron is safe. CSV of ints.
    deadline_reminder_days: str = "4,2,1"
    # Channel-post pacing: keep the WhatsApp channel (and FB/IG) from bursting
    # when a cron publishes a batch. WA posts reserve a slot >= this many
    # minutes after the last one (excess deferred via the queue, never dropped);
    # no more than this many channel posts go out per UTC day.
    channel_post_min_gap_minutes: int = 20
    channel_post_daily_cap: int = 12
    # Random 0..N extra minutes on top of the gap so the channel doesn't post
    # at robotic exact intervals.
    channel_post_jitter_minutes: int = 10
    # Daytime posting window (local time). Channel posts scheduled outside
    # [start, end) are pushed to the next window opening, so a batch enqueued
    # by the overnight cron lands in business hours instead of at 02:00. Times
    # are in the local zone `channel_post_tz_offset_hours` east of UTC.
    # Set start == end (or start > end) to disable the window entirely.
    channel_post_window_start_hour: int = 7
    channel_post_window_end_hour: int = 21
    # Zambia is CAT, UTC+2, no DST.
    channel_post_tz_offset_hours: int = 2

    # Daily WhatsApp match digest: spread sends across [start, end) local hours
    # so a 07:00 cron doesn't fire every user's digest in the same burst (WAHA
    # rate-limit / spam risk). Each user gets a deterministic jittered slot in
    # the window; the digest cron should tick every ~15 min across it. Start ==
    # end disables the spread (send immediately when the cron fires).
    whatsapp_digest_window_start_hour: int = 7
    whatsapp_digest_window_end_hour: int = 9

    # Central pacing for 1:1 WhatsApp sends from the single WAHA number
    # (enforced in the queue dispatcher). A burst of near-identical messages
    # from one number is the main WhatsApp ban risk, so non-transactional
    # sends are spaced out and capped per local day. OTPs / user-initiated
    # replies bypass the gap and the cap (but still count toward the cap).
    # 0 disables the respective limit.
    whatsapp_send_min_gap_seconds: int = 20
    whatsapp_daily_send_cap: int = 200
    # Max seconds one queue-drain call may spend sleeping between paced sends.
    whatsapp_drain_time_budget_seconds: int = 45

    # Instant WhatsApp alert for ONE strong new match (paid tiers only).
    instant_match_alert_enabled: bool = True
    instant_match_alert_min_score: float = 75.0
    instant_match_alert_max_per_day: int = 1

    # Admin/health alerts: one alert per incident + one recovery message.
    # Hours before a STILL-open incident sends one reminder (also the safety
    # net if the recovery signal is ever missed); 0 = never repeat.
    admin_alert_repeat_hours: int = 24
    # Hour bucket for n8n error alerts (one per workflow per bucket).
    ops_alert_bucket_hours: int = 6

    # Email unsubscribe. Token signing key falls back to jwt_secret.
    unsubscribe_secret: str = ""
    # Set true ONLY after the published Resend digest template renders a
    # {{{UNSUBSCRIBE_URL}}} link; otherwise digests use the inline HTML
    # (which always carries the unsubscribe footer).
    resend_template_supports_unsubscribe: bool = False

    # Social card themes v2: render the local Pillow cards on the dark
    # palette variant by default. Per-call `dark=` overrides still win.
    social_card_dark_mode: bool = False

    # n8n health probe for the admin Service health tiles. Docker-compose
    # DNS name by default; override when n8n runs elsewhere.
    n8n_health_url: str = "http://n8n:5678/healthz"

    # Social asset generation integrations (admin > social postings).
    # All optional: when unset the integrations report disabled and the
    # admin UI shows a "configure key" state instead of erroring.
    # The *_api_enabled flags are kill switches — keys can stay set while an
    # integration is turned off (e.g. to freeze paid Seedance generation).
    canva_api_enabled: bool = True
    canva_api_token: str = ""
    canva_brand_template_id: str = ""
    seedance_api_enabled: bool = True
    seedance_api_key: str = ""
    seedance_base_url: str = "https://ark.ap-southeast.bytepluses.com/api/v3"
    seedance_model: str = "seedance-1-0-lite-t2v"

    # Facebook Page + Instagram publishing via the Graph API. Optional and
    # best-effort: unset -> those channels report disabled and are skipped.
    # Instagram requires facebook_page_access_token + a linked IG business id
    # and a public image URL (the social-cards bucket provides one).
    social_graph_enabled: bool = True  # kill switch
    facebook_page_id: str = ""
    facebook_page_access_token: str = ""
    instagram_business_id: str = ""
    graph_api_version: str = "v21.0"

    model_config = {"env_file": ".env", "env_file_encoding": "utf-8"}

    @field_validator("admin_alert_phone", mode="before")
    @classmethod
    def _normalize_admin_alert_phone(cls, value: object) -> str:
        if value is None or not str(value).strip():
            return ""
        return normalize_zambian_e164_phone(str(value))

    @model_validator(mode="after")
    def _validate_embedding_provider(self) -> Self:
        if self.embedding_via_openrouter:
            if not self.openrouter_api_key.strip():
                raise ValueError(
                    "OPENROUTER_API_KEY is required when EMBEDDING_VIA_OPENROUTER=true"
                )
        elif not self.gemini_api_key.strip():
            raise ValueError(
                "GEMINI_API_KEY is required when EMBEDDING_VIA_OPENROUTER is false"
            )
        return self


def resolve_admin_api_key(settings: Settings) -> str:
    """Privileged admin secret (tier config, broadcast compose).

    Cron/ingest routes use INGEST_API_KEY via require_cron_api_key instead.
    Legacy single-key deployments leave this empty and admin_auth falls back
    to INGEST_API_KEY with a deprecation warning.
    """
    return (settings.admin_api_key or "").strip()


@lru_cache
def get_settings() -> Settings:
    return Settings()
