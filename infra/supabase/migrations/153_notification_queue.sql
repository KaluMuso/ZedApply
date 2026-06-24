-- 153_notification_queue.sql
--
-- Central WhatsApp notification queue with retry, receipts, and dead letters.

BEGIN;

CREATE TABLE IF NOT EXISTS public.notification_queue (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id uuid REFERENCES public.users(id) ON DELETE SET NULL,
    channel text NOT NULL CHECK (channel IN ('whatsapp_1to1', 'whatsapp_channel', 'whatsapp_admin')),
    destination text NOT NULL,
    message_type text NOT NULL,
    body text NOT NULL,
    metadata jsonb NOT NULL DEFAULT '{}'::jsonb,
    status text NOT NULL DEFAULT 'pending' CHECK (
        status IN ('pending', 'processing', 'sent', 'failed', 'dead_letter')
    ),
    priority integer NOT NULL DEFAULT 0,
    attempt_count integer NOT NULL DEFAULT 0 CHECK (attempt_count >= 0),
    max_attempts integer NOT NULL DEFAULT 7 CHECK (max_attempts >= 1),
    next_attempt_at timestamptz NOT NULL DEFAULT now(),
    idempotency_key text,
    waha_message_id text,
    last_error text,
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    sent_at timestamptz
);

CREATE UNIQUE INDEX IF NOT EXISTS idx_notification_queue_idempotency
    ON public.notification_queue (idempotency_key)
    WHERE idempotency_key IS NOT NULL;

CREATE INDEX IF NOT EXISTS idx_notification_queue_dispatch
    ON public.notification_queue (status, next_attempt_at, priority DESC)
    WHERE status IN ('pending', 'failed');

CREATE INDEX IF NOT EXISTS idx_notification_queue_user_created
    ON public.notification_queue (user_id, created_at DESC);

CREATE INDEX IF NOT EXISTS idx_notification_queue_waha_message_id
    ON public.notification_queue (waha_message_id)
    WHERE waha_message_id IS NOT NULL;

CREATE TABLE IF NOT EXISTS public.notification_attempts (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    queue_id uuid NOT NULL REFERENCES public.notification_queue(id) ON DELETE CASCADE,
    attempt_number integer NOT NULL CHECK (attempt_number >= 1),
    status text NOT NULL CHECK (status IN ('success', 'failure')),
    error_message text,
    waha_response jsonb,
    attempted_at timestamptz NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_notification_attempts_queue
    ON public.notification_attempts (queue_id, attempted_at DESC);

CREATE TABLE IF NOT EXISTS public.notification_receipts (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    queue_id uuid REFERENCES public.notification_queue(id) ON DELETE SET NULL,
    user_id uuid REFERENCES public.users(id) ON DELETE SET NULL,
    waha_message_id text NOT NULL,
    status text NOT NULL CHECK (status IN ('sent', 'delivered', 'read', 'failed')),
    raw_payload jsonb,
    recorded_at timestamptz NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_notification_receipts_queue
    ON public.notification_receipts (queue_id, recorded_at DESC);

CREATE INDEX IF NOT EXISTS idx_notification_receipts_waha_message
    ON public.notification_receipts (waha_message_id, recorded_at DESC);

CREATE TABLE IF NOT EXISTS public.notification_dead_letters (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    queue_id uuid NOT NULL UNIQUE REFERENCES public.notification_queue(id) ON DELETE CASCADE,
    user_id uuid REFERENCES public.users(id) ON DELETE SET NULL,
    channel text NOT NULL,
    destination text NOT NULL,
    message_type text NOT NULL,
    body text NOT NULL,
    metadata jsonb NOT NULL DEFAULT '{}'::jsonb,
    last_error text NOT NULL,
    attempts integer NOT NULL CHECK (attempts >= 1),
    moved_at timestamptz NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_notification_dead_letters_moved
    ON public.notification_dead_letters (moved_at DESC);

CREATE TABLE IF NOT EXISTS public.waha_health_snapshots (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    session_name text NOT NULL DEFAULT 'default',
    is_healthy boolean NOT NULL,
    session_status text,
    sessions_json jsonb,
    checked_at timestamptz NOT NULL DEFAULT now(),
    alert_sent_at timestamptz,
    dashboard_flag boolean NOT NULL DEFAULT false
);

CREATE INDEX IF NOT EXISTS idx_waha_health_checked
    ON public.waha_health_snapshots (checked_at DESC);

ALTER TABLE public.notification_queue ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.notification_attempts ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.notification_receipts ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.notification_dead_letters ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.waha_health_snapshots ENABLE ROW LEVEL SECURITY;

COMMENT ON TABLE public.notification_queue IS
    'Outbound WhatsApp message queue. All WAHA sends must pass through here.';
COMMENT ON TABLE public.notification_attempts IS
    'Per-attempt audit log for notification_queue dispatch.';
COMMENT ON TABLE public.notification_receipts IS
    'Delivery receipts from WAHA message.ack webhooks.';
COMMENT ON TABLE public.notification_dead_letters IS
    'Messages that exhausted all retry attempts.';
COMMENT ON TABLE public.waha_health_snapshots IS
    'Periodic WAHA session health checks for admin monitoring.';

COMMIT;
