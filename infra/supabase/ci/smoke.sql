-- Smoke test after all migrations: the matching RPC must at least plan and
-- resolve every function/table/column it references. A business-logic error
-- (e.g. user has no CV) is acceptable; syntax / undefined-object errors are not.
DO $$
DECLARE
  n bigint;
BEGIN
  BEGIN
    SELECT count(*) INTO n
    FROM public.match_jobs_for_user('00000000-0000-0000-0000-000000000000'::uuid, 50, 50);
    RAISE NOTICE 'smoke: match_jobs_for_user returned % rows', n;
  EXCEPTION
    WHEN syntax_error OR undefined_function OR undefined_table
         OR undefined_column OR undefined_object OR undefined_parameter
         OR invalid_name OR ambiguous_column OR ambiguous_function THEN
      RAISE;  -- real schema/contract breakage: fail the job
    WHEN OTHERS THEN
      -- e.g. "no CV for user" raised by the function itself
      RAISE NOTICE 'smoke: match_jobs_for_user raised (acceptable): % [%]', SQLERRM, SQLSTATE;
  END;
END $$;
