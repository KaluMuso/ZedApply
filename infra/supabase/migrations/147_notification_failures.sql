-- 147_notification_failures.sql
--
-- PURPOSE (audit R2 / Stage 5): dead-letter log for repeated WAHA/Resend failures.

BEGIN;

CREATE TABLE IF NOT EXISTS public.notification_failures (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id uuid REFERENCES public.users(id) ON DELETE SET NULL,
    channel text NOT NULL,
    destination text,
    payload_preview text,
    error_message text NOT NULL,
    attempts integer NOT NULL DEFAULT 1 CHECK (attempts >= 1),
    created_at timestamptz NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_notification_failures_user_created
    ON public.notification_failures (user_id, created_at DESC);

CREATE INDEX IF NOT EXISTS idx_notification_failures_channel_created
    ON public.notification_failures (channel, created_at DESC);

ALTER TABLE public.notification_failures ENABLE ROW LEVEL SECURITY;

COMMENT ON TABLE public.notification_failures IS
    'Dead-letter log when outbound notification delivery fails after retries.';

COMMIT;
