-- 185: engagement polls for the WhatsApp channel.
--
-- Polls drive channel engagement (WhatsApp shows vote counts inline). We queue
-- a batch, spread it across several days at fuzzed (jittered) times inside the
-- daytime posting window, and a tick sends the due ones via WAHA sendPoll.
CREATE TABLE IF NOT EXISTS public.channel_polls (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    question text NOT NULL,
    -- WhatsApp allows 2..12 options; enforced in the service layer.
    options jsonb NOT NULL,
    multiple_answers boolean NOT NULL DEFAULT false,
    -- Fuzzed send time inside the posting window (07:00-21:00 CAT).
    scheduled_for timestamptz NOT NULL,
    -- scheduled -> sent | failed | skipped
    status text NOT NULL DEFAULT 'scheduled',
    sent_at timestamptz,
    waha_message_id text,
    last_error text,
    created_at timestamptz NOT NULL DEFAULT now()
);

-- The send tick claims due, still-scheduled rows in fire order.
CREATE INDEX IF NOT EXISTS idx_channel_polls_due
    ON public.channel_polls (scheduled_for)
    WHERE status = 'scheduled';
