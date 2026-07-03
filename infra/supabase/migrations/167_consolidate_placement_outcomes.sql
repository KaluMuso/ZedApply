-- 167_consolidate_placement_outcomes.sql
--
-- PURPOSE (schema drift audit 2026-07-03, follow-up to PR #413 / the
-- 2026-07-02 phantom-ledger incident)
-- --------------------------------------------------------------------------
-- 155 and 156 (parallel PRs #394 / #396) declare CONFLICTING
-- placement_outcomes schemas. Production resolved this as a HYBRID:
--   * 155's table body won (cohort_member_id NOT NULL, outcome_type, sector,
--     province, time_to_placement_days, recorded_by_user_id, notes) — this is
--     the shape apps/backend/app/services/institution_analytics.py queries;
--   * 156's link columns (institution_id, cohort_id) were later added via
--     dashboard WITHOUT foreign keys, so 156's
--     idx_placement_outcomes_institution could be created;
--   * 156's tail objects were never applied: idx_placement_outcomes_user,
--     trg_placement_outcomes_touch, and BOTH RLS policies — leaving the table
--     with RLS ENABLED and ZERO policies (invisible to authenticated
--     PostgREST; only service_role could read it).
--
-- This migration canonicalises the hybrid as THE placement_outcomes schema:
--   1. link columns exist (no-op on prod) with proper FKs (prod lacked them);
--   2. 156's remaining index, touch trigger, and policies are created;
--   3. 156's variant-only columns (placement_type, employer_name, metadata,
--      user_id NOT NULL) are explicitly NOT adopted — nothing references them.
--
-- FRESH-APPLY CAVEAT: on a truly-from-zero build, 156 still aborts at
-- idx_placement_outcomes_institution (column absent at that point, 155's
-- table body wins the CREATE IF NOT EXISTS race). Same accepted residual as
-- 139's header: fixing it would require editing immutable 156. Fresh builds
-- must pre-create the two link columns before applying 156 (documented in
-- SCHEMA_DRIFT_AUDIT_2026_07_03.md).
--
-- IDEMPOTENT: every statement is guarded. placement_outcomes has 0 rows in
-- prod (2026-07-03), so FK validation is trivially safe.

BEGIN;

-- ── 1. Link columns + FKs ───────────────────────────────────────────────
ALTER TABLE public.placement_outcomes
    ADD COLUMN IF NOT EXISTS institution_id UUID,
    ADD COLUMN IF NOT EXISTS cohort_id UUID;

DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM pg_constraint
        WHERE conrelid = 'public.placement_outcomes'::regclass
          AND conname = 'placement_outcomes_institution_id_fkey'
    ) THEN
        ALTER TABLE public.placement_outcomes
            ADD CONSTRAINT placement_outcomes_institution_id_fkey
            FOREIGN KEY (institution_id)
            REFERENCES public.institutions(id) ON DELETE SET NULL;
    END IF;

    IF NOT EXISTS (
        SELECT 1 FROM pg_constraint
        WHERE conrelid = 'public.placement_outcomes'::regclass
          AND conname = 'placement_outcomes_cohort_id_fkey'
    ) THEN
        ALTER TABLE public.placement_outcomes
            ADD CONSTRAINT placement_outcomes_cohort_id_fkey
            FOREIGN KEY (cohort_id)
            REFERENCES public.cohorts(id) ON DELETE SET NULL;
    END IF;
END;
$$;

-- ── 2. 156's indexes (institution one exists on prod; user one was missing)
CREATE INDEX IF NOT EXISTS idx_placement_outcomes_institution
    ON public.placement_outcomes (institution_id, cohort_id);

CREATE INDEX IF NOT EXISTS idx_placement_outcomes_user
    ON public.placement_outcomes (user_id, created_at DESC);

-- ── 3. 156's touch trigger (missing on prod; _touch_updated_at exists) ──
DROP TRIGGER IF EXISTS trg_placement_outcomes_touch ON public.placement_outcomes;
CREATE TRIGGER trg_placement_outcomes_touch
    BEFORE UPDATE ON public.placement_outcomes
    FOR EACH ROW EXECUTE FUNCTION public._touch_updated_at();

-- ── 4. RLS policies (156 declared them; prod had RLS on with NO policies)
ALTER TABLE public.placement_outcomes ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS placement_outcomes_select ON public.placement_outcomes;
CREATE POLICY placement_outcomes_select ON public.placement_outcomes
    FOR SELECT TO authenticated
    USING (
        user_id = auth.uid()
        OR EXISTS (
            SELECT 1 FROM public.institution_members im
            WHERE im.institution_id = placement_outcomes.institution_id
              AND im.user_id = auth.uid()
              AND im.role IN ('counselor', 'admin')
              AND im.status = 'active'
        )
        OR EXISTS (
            SELECT 1 FROM public.users u
            WHERE u.id = auth.uid() AND u.role IN ('admin', 'superadmin')
        )
    );

DROP POLICY IF EXISTS placement_outcomes_admin_all ON public.placement_outcomes;
CREATE POLICY placement_outcomes_admin_all ON public.placement_outcomes
    FOR ALL TO authenticated
    USING (
        EXISTS (
            SELECT 1 FROM public.users u
            WHERE u.id = auth.uid() AND u.role IN ('admin', 'superadmin')
        )
    )
    WITH CHECK (
        EXISTS (
            SELECT 1 FROM public.users u
            WHERE u.id = auth.uid() AND u.role IN ('admin', 'superadmin')
        )
    );

COMMIT;
