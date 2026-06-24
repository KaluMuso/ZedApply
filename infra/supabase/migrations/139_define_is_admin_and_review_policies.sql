-- 139_define_is_admin_and_review_policies.sql
--
-- PURPOSE (audit AUDIT_2026_06_24.md, finding C3)
-- ----------------------------------------------
-- 132_admin_review_actions.sql creates an RLS policy that calls
-- public.is_admin(), but that function is NOT defined in any tracked migration.
-- Production has it defined manually (configuration drift), so 132 succeeded
-- there; a fresh `supabase db push` from the repo alone aborts at 132 with
-- "function public.is_admin() does not exist".
--
-- This migration defines is_admin() idempotently and re-creates the
-- admin_review_actions policy so that:
--   * production (ledger already past 132) gains the missing function as a
--     tracked object, eliminating the drift; and
--   * any environment already migrated through >= 132 becomes consistent.
--
-- FRESH-APPLY CAVEAT (documented residual risk, see Change Report):
--   Because 132 is immutable (already applied in prod) and sorts before this
--   file, a truly-from-zero `supabase db push` still fails at 132 before
--   reaching 137. Full zero-state reproducibility requires either editing 132
--   (rejected: immutability invariant) or renumbering (rejected: prod ledger
--   desync). Recommended fresh-build procedure: run the is_admin() definition
--   block below FIRST, then apply the full migration set. Tracked as a
--   follow-up requiring separate approval to touch 132.
--
-- SECURITY:
--   * SECURITY DEFINER + pinned search_path (Supabase advisor 0011 hardening),
--     matching the pattern in 090/109.
--   * Fail-closed: returns false when auth.uid() is NULL (e.g. service-role or
--     unauthenticated PostgREST context). The backend uses the service_role key
--     which bypasses RLS, so this function only governs direct authenticated
--     PostgREST access.
--   * EXECUTE granted to authenticated/service_role; not to anon.

BEGIN;

CREATE OR REPLACE FUNCTION public.is_admin()
RETURNS boolean
LANGUAGE sql
STABLE
SECURITY DEFINER
SET search_path = public, pg_catalog
AS $$
    SELECT EXISTS (
        SELECT 1
        FROM public.users u
        WHERE u.id = auth.uid()
          AND u.role IN ('admin', 'superadmin')
    );
$$;

COMMENT ON FUNCTION public.is_admin() IS
    'True when the current authenticated user (auth.uid()) has role admin or '
    'superadmin. Fail-closed when auth.uid() is NULL. Used by RLS policies for '
    'direct PostgREST access; backend service_role bypasses RLS.';

REVOKE ALL ON FUNCTION public.is_admin() FROM PUBLIC;
REVOKE ALL ON FUNCTION public.is_admin() FROM anon;
GRANT EXECUTE ON FUNCTION public.is_admin() TO authenticated;
GRANT EXECUTE ON FUNCTION public.is_admin() TO service_role;

-- Re-create the 132 policy idempotently now that is_admin() is guaranteed to
-- exist. Guarded by table existence so this is safe even if 132 has not run.
DO $$
BEGIN
    IF EXISTS (
        SELECT 1 FROM information_schema.tables
        WHERE table_schema = 'public' AND table_name = 'admin_review_actions'
    ) THEN
        EXECUTE 'ALTER TABLE public.admin_review_actions ENABLE ROW LEVEL SECURITY';
        EXECUTE 'DROP POLICY IF EXISTS "Admins can manage admin_review_actions" ON public.admin_review_actions';
        EXECUTE 'CREATE POLICY "Admins can manage admin_review_actions" '
                'ON public.admin_review_actions FOR ALL '
                'USING (public.is_admin()) WITH CHECK (public.is_admin())';
    ELSE
        RAISE NOTICE '137: admin_review_actions table absent; policy skipped (will be created by 132)';
    END IF;
END;
$$;

COMMIT;
