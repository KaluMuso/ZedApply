-- 197_black_friday_trial.sql
--
-- PURPOSE: support the "Black Friday weekend special" (30 days free Professional
-- for Free users, +30 days for paid users, quota reset, one announcement each)
-- and close the expired-subscription gap found while preparing it.
--
-- 1. subscriptions.grant_campaign   - marks a row granted by a campaign (NULL = real billing).
-- 2. users.match_quota_window_start - optional per-user floor for the delivery-quota window
--                                     (read by app/services/matching.py _billing_period_start).
-- 3. plan_grants                    - audit + idempotency ledger (one row per campaign+user).
-- 4. campaign_sends                 - announcement dedupe ledger (one row per campaign+user+channel).
-- 5. downgrade_expired_subscriptions() v2 - also catches users whose users.subscription_expires_at
--    is NULL but whose active paid subscriptions row has a past current_period_end.
--
-- Nothing here changes any user's data. The campaign scripts do that, only with --apply.
-- ROLLBACK: see ROLLBACK_NOTES.md (drop the two tables and the two columns; re-run 053 for the RPC body).

BEGIN;

ALTER TABLE public.subscriptions
    ADD COLUMN IF NOT EXISTS grant_campaign TEXT;

COMMENT ON COLUMN public.subscriptions.grant_campaign IS
    'Campaign key when this period was granted free (e.g. black_friday_2026); NULL for real billing.';

ALTER TABLE public.users
    ADD COLUMN IF NOT EXISTS match_quota_window_start TIMESTAMPTZ;

COMMENT ON COLUMN public.users.match_quota_window_start IS
    'When set, delivered-match quota counts only matches credited at/after this instant (a per-user quota reset). The window is max(Lusaka month start, this).';

CREATE TABLE IF NOT EXISTS public.plan_grants (
    id                   UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    campaign_key         TEXT NOT NULL,
    user_id              UUID NOT NULL REFERENCES public.users(id) ON DELETE CASCADE,
    kind                 TEXT NOT NULL CHECK (kind IN ('trial', 'paid_extension')),
    prior_tier           TEXT,
    prior_expires_at     TIMESTAMPTZ,
    prior_period_end     TIMESTAMPTZ,
    prior_sub_tier       TEXT,
    prior_sub_status     TEXT,
    new_tier             TEXT NOT NULL,
    new_expires_at       TIMESTAMPTZ NOT NULL,
    quota_window_start   TIMESTAMPTZ,
    applied_by           TEXT NOT NULL DEFAULT 'black_friday_trial.py',
    applied_at           TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (campaign_key, user_id)
);

CREATE INDEX IF NOT EXISTS idx_plan_grants_user ON public.plan_grants (user_id, applied_at DESC);
ALTER TABLE public.plan_grants ENABLE ROW LEVEL SECURITY;
COMMENT ON TABLE public.plan_grants IS
    'Audit + idempotency ledger for campaign plan grants (prior values kept so a grant can be reverted by hand).';

CREATE TABLE IF NOT EXISTS public.campaign_sends (
    id             UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    campaign_key   TEXT NOT NULL,
    user_id        UUID NOT NULL REFERENCES public.users(id) ON DELETE CASCADE,
    channel        TEXT NOT NULL CHECK (channel IN ('whatsapp', 'email')),
    queue_id       UUID,
    scheduled_for  TIMESTAMPTZ,
    created_at     TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (campaign_key, user_id, channel)
);

CREATE INDEX IF NOT EXISTS idx_campaign_sends_campaign ON public.campaign_sends (campaign_key, channel);
ALTER TABLE public.campaign_sends ENABLE ROW LEVEL SECURITY;
COMMENT ON TABLE public.campaign_sends IS
    'Announcement dedupe ledger: a user is never messaged twice on a channel for one campaign_key.';

-- v2: a paid user is lapsed when the best-known end date has passed. users.subscription_expires_at
-- wins when set (it is what access checks read); the active subscriptions row is the fallback so a
-- user whose denormalized expiry is NULL no longer stays paid forever. A user whose users row says
-- the plan runs on (e.g. a manual extension) is NOT downgraded just because the subscriptions row lags.
CREATE OR REPLACE FUNCTION public.downgrade_expired_subscriptions()
RETURNS INTEGER
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = public
AS $$
DECLARE
    v_count INTEGER;
BEGIN
    WITH expired AS (
        SELECT u.id AS user_id
        FROM public.users u
        LEFT JOIN public.subscriptions s
               ON s.user_id = u.id AND s.status = 'active' AND s.tier <> 'free'
        WHERE u.subscription_tier <> 'free'
          AND COALESCE(u.subscription_expires_at, s.current_period_end) IS NOT NULL
          AND COALESCE(u.subscription_expires_at, s.current_period_end) < NOW()
    ),
    subs AS (
        UPDATE public.subscriptions s
        SET
            tier = 'free',
            status = 'cancelled',
            cancelled_at = NOW(),
            current_period_end = NOW(),
            updated_at = NOW()
        FROM expired e
        WHERE s.user_id = e.user_id
          AND s.status = 'active'
        RETURNING s.user_id
    )
    UPDATE public.users u
    SET
        subscription_tier = 'free',
        subscription_expires_at = NULL,
        subscription_renews_at = NULL,
        updated_at = NOW()
    FROM expired e
    WHERE u.id = e.user_id;

    GET DIAGNOSTICS v_count = ROW_COUNT;
    RETURN v_count;
END;
$$;

COMMIT;
