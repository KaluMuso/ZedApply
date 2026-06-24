-- 143_credit_matches_atomic.sql
--
-- PURPOSE (audit M3 / IMPLEMENTATION_MASTER_PLAN Stage 5)
-- Atomically credit uncredited match rows up to the monthly delivery quota.
-- Eliminates TOCTOU between count + per-row UPDATE in credit_matches_for_cycle.

BEGIN;

CREATE OR REPLACE FUNCTION public.credit_matches_for_cycle(
    p_user_id uuid,
    p_job_ids uuid[],
    p_quota integer,
    p_month_start timestamptz,
    p_now timestamptz DEFAULT now()
)
RETURNS TABLE(job_id uuid)
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = public
AS $$
BEGIN
    IF p_user_id IS NULL
       OR p_job_ids IS NULL
       OR array_length(p_job_ids, 1) IS NULL
       OR p_quota IS NULL
       OR p_quota <= 0 THEN
        RETURN;
    END IF;

    RETURN QUERY
    UPDATE public.matches AS m
    SET credited_at = p_now
    WHERE m.id IN (
        SELECT m2.id
        FROM public.matches AS m2
        WHERE m2.user_id = p_user_id
          AND m2.job_id = ANY (p_job_ids)
          AND m2.credited_at IS NULL
          AND m2.status IN ('new', 'viewed', 'applied', 'saved')
        ORDER BY m2.score DESC NULLS LAST, m2.created_at ASC
        LIMIT GREATEST(
            0,
            p_quota - (
                SELECT COUNT(*)::integer
                FROM public.matches AS mc
                WHERE mc.user_id = p_user_id
                  AND mc.credited_at >= p_month_start
                  AND mc.status IN ('new', 'viewed', 'applied', 'saved')
            )
        )
        FOR UPDATE OF m2 SKIP LOCKED
    )
    RETURNING m.job_id;
END;
$$;

COMMENT ON FUNCTION public.credit_matches_for_cycle(uuid, uuid[], integer, timestamptz, timestamptz) IS
    'Atomically set credited_at on up to remaining monthly quota for user/job pairs.';

REVOKE ALL ON FUNCTION public.credit_matches_for_cycle(uuid, uuid[], integer, timestamptz, timestamptz)
    FROM PUBLIC, anon, authenticated;
GRANT EXECUTE ON FUNCTION public.credit_matches_for_cycle(uuid, uuid[], integer, timestamptz, timestamptz)
    TO service_role;

COMMIT;
