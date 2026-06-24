-- 139: Growth automation — activity, channel publish log, referral clicks, content posts, metrics

BEGIN;

ALTER TABLE public.users
    ADD COLUMN IF NOT EXISTS last_active_at TIMESTAMPTZ;

CREATE INDEX IF NOT EXISTS idx_users_last_active_at
    ON public.users (last_active_at DESC NULLS LAST)
    WHERE is_active = TRUE;

COMMENT ON COLUMN public.users.last_active_at IS
    'Updated on authenticated API activity; drives retention nudges.';

-- Channel / social publish dedup and metrics (WAHA @newsletter, facebook webhook, etc.)
CREATE TABLE IF NOT EXISTS public.channel_publish_log (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    job_id UUID REFERENCES public.jobs(id) ON DELETE SET NULL,
    channel TEXT NOT NULL CHECK (channel IN (
        'whatsapp_channel', 'facebook_group', 'telegram_backup', 'behavioral_hook'
    )),
    publish_kind TEXT NOT NULL DEFAULT 'new_job' CHECK (publish_kind IN (
        'new_job', 'trending', 'deadline_alert', 'high_salary', 'graduate',
        'behavioral', 'weekly_growth', 'retention', 'referral', 'content_factory'
    )),
    external_id TEXT,
    success BOOLEAN NOT NULL DEFAULT FALSE,
    error_message TEXT,
    payload_preview TEXT,
    published_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (job_id, channel, publish_kind)
);

CREATE INDEX IF NOT EXISTS idx_channel_publish_log_published
    ON public.channel_publish_log (published_at DESC);

-- Referral click tracking (anti-fraud via hashed IP/device)
CREATE TABLE IF NOT EXISTS public.referral_clicks (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    referrer_user_id UUID NOT NULL REFERENCES public.users(id) ON DELETE CASCADE,
    referral_code TEXT NOT NULL,
    ip_hash TEXT,
    device_hash TEXT,
    user_agent TEXT,
    landing_path TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_referral_clicks_referrer
    ON public.referral_clicks (referrer_user_id, created_at DESC);

-- Generated marketing content storage
CREATE TABLE IF NOT EXISTS public.content_posts (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    kind TEXT NOT NULL CHECK (kind IN (
        'cv_tip', 'interview_tip', 'career_advice', 'market_insight',
        'scholarship', 'reel_script', 'tiktok_script', 'shorts_script', 'carousel'
    )),
    platform TEXT NOT NULL DEFAULT 'internal' CHECK (platform IN (
        'internal', 'whatsapp_channel', 'facebook', 'telegram', 'google_drive'
    )),
    title TEXT,
    body TEXT NOT NULL,
    metadata JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_content_posts_created
    ON public.content_posts (created_at DESC);

-- Automation run counters (measurable success/failure)
CREATE TABLE IF NOT EXISTS public.automation_metrics (
    name TEXT PRIMARY KEY,
    success_count BIGINT NOT NULL DEFAULT 0,
    failure_count BIGINT NOT NULL DEFAULT 0,
    last_success_at TIMESTAMPTZ,
    last_failure_at TIMESTAMPTZ,
    last_error TEXT,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

INSERT INTO public.automation_metrics (name) VALUES
    ('channel_publish'),
    ('behavioral_content'),
    ('weekly_growth_loop'),
    ('retention_engine'),
    ('referral_weekly'),
    ('content_factory')
ON CONFLICT (name) DO NOTHING;

COMMIT;
