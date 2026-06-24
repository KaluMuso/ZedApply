-- Migration: 139_company_logos_and_contact_quota.sql
-- 1. Public company-logos storage bucket (admin upload via backend service role).
-- 2. Atomic employer contact-quota reserve/release RPCs (fixes TOCTOU race
--    between assert_contact_quota + increment_contact_usage in employers.py).

BEGIN;

-- ── 1. company-logos bucket ───────────────────────────────────────────────
INSERT INTO storage.buckets (id, name, public, file_size_limit, allowed_mime_types)
VALUES (
    'company-logos',
    'company-logos',
    TRUE,
    2097152, -- 2 MB
    ARRAY['image/jpeg', 'image/png', 'image/webp', 'image/svg+xml']
)
ON CONFLICT (id) DO UPDATE SET
    public = EXCLUDED.public,
    file_size_limit = EXCLUDED.file_size_limit,
    allowed_mime_types = EXCLUDED.allowed_mime_types;

DROP POLICY IF EXISTS "Public can view company logos" ON storage.objects;
CREATE POLICY "Public can view company logos"
    ON storage.objects FOR SELECT
    TO public
    USING (bucket_id = 'company-logos');


-- ── 2. Atomic contact quota reserve ───────────────────────────────────────
-- Lite tier cap (5) is embedded here to match EMPLOYER_CONTACT_LIMITS in
-- apps/backend/app/schemas/employer.py. Pro tier is unlimited.
CREATE OR REPLACE FUNCTION public.try_increment_employer_contact_usage(p_employer_id uuid)
RETURNS jsonb
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = public
AS $$
DECLARE
    v_row public.employer_subscriptions%ROWTYPE;
BEGIN
    UPDATE public.employer_subscriptions
    SET contacts_used_this_period = contacts_used_this_period + 1
    WHERE employer_id = p_employer_id
      AND status = 'active'
      AND current_period_end > NOW()
      AND (
          tier = 'pro'
          OR (tier = 'lite' AND contacts_used_this_period < 5)
      )
    RETURNING * INTO v_row;

    IF FOUND THEN
        RETURN jsonb_build_object(
            'ok', TRUE,
            'contacts_used', v_row.contacts_used_this_period,
            'tier', v_row.tier
        );
    END IF;

    SELECT * INTO v_row
    FROM public.employer_subscriptions
    WHERE employer_id = p_employer_id
    LIMIT 1;

    IF NOT FOUND THEN
        RETURN jsonb_build_object('ok', FALSE, 'reason', 'no_subscription');
    END IF;

    IF v_row.status <> 'active' OR v_row.current_period_end <= NOW() THEN
        RETURN jsonb_build_object('ok', FALSE, 'reason', 'inactive_subscription');
    END IF;

    RETURN jsonb_build_object(
        'ok', FALSE,
        'reason', 'quota_exceeded',
        'tier', v_row.tier,
        'contacts_used', v_row.contacts_used_this_period
    );
END;
$$;

COMMENT ON FUNCTION public.try_increment_employer_contact_usage(uuid) IS
    'Atomically increments contacts_used_this_period when under the Lite (5) cap '
    'or on Pro (unlimited). Returns {ok, contacts_used, tier} or {ok:false, reason}.';


CREATE OR REPLACE FUNCTION public.release_employer_contact_usage(p_employer_id uuid)
RETURNS void
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = public
AS $$
BEGIN
    UPDATE public.employer_subscriptions
    SET contacts_used_this_period = GREATEST(0, contacts_used_this_period - 1)
    WHERE employer_id = p_employer_id
      AND contacts_used_this_period > 0;
END;
$$;

COMMENT ON FUNCTION public.release_employer_contact_usage(uuid) IS
    'Compensating decrement when a reserved contact request fails after quota was taken.';

GRANT EXECUTE ON FUNCTION public.try_increment_employer_contact_usage(uuid) TO service_role;
GRANT EXECUTE ON FUNCTION public.release_employer_contact_usage(uuid) TO service_role;

COMMIT;
