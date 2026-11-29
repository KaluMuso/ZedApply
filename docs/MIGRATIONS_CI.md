# Migration CI and the manual production apply

## What CI does (plain English)

Every pull request that touches `infra/supabase/migrations/**` (and every push
to `master` that does) runs the **Migration guard** workflow
(`.github/workflows/migration-guard.yml`). It has two jobs:

1. **prefix-collision-check** runs `scripts/check_migration_collisions.sh`.
   Two files may not share a number prefix, except the legacy pairs that are
   already allowlisted in that script.
2. **apply-migrations-on-disposable-postgres** starts a throwaway Postgres 17
   with pgvector inside GitHub Actions, replays every migration in filename
   order, and then runs a smoke query. Nothing is kept afterwards. No Supabase
   project, no secrets, no cost.

It replaces the old `dry-run-against-staging` job, which pointed at a paused
staging project and silently skipped itself.

### How the throwaway database is built

Plain Postgres is not Supabase, so `infra/supabase/ci/bootstrap.sql` adds the
smallest set of stand-ins the migrations rely on:

- roles `anon`, `authenticated`, `service_role`
- schemas `auth` (with `auth.users`, `auth.uid()`, `auth.role()`, `auth.jwt()`),
  `storage` (`buckets`, `objects`, `foldername()`), `supabase_migrations`
  (`schema_migrations`) and `extensions`
- extensions `pg_trgm` and `pgcrypto` (Supabase preinstalls them). `vector` and
  `uuid-ossp` are created by the migrations themselves.
- `pg_cron` is a **stub** (`infra/supabase/ci/pg_cron_stub/`). It records
  `cron.schedule(...)` calls in `cron.job` but never runs them, so migrations
  that schedule jobs still execute end to end.

We use the `pgvector/pgvector:pg17` image rather than the `supabase/postgres`
image because it starts quickly and reliably in Actions, and a stub bootstrap
that we can read and fix is easier to keep working than a full Supabase stack.

### What it checks

- `scripts/ci_apply_migrations.sh` applies `infra/supabase/migrations/*.sql` in
  plain filename order (`LC_ALL=C sort`), stopping on the first error. The
  failing file name is printed and shown as a GitHub annotation.
- Smoke test (`infra/supabase/ci/smoke.sql`): runs
  `SELECT count(*) FROM public.match_jobs_for_user('0000...'::uuid, 50, 50)`.
  An error raised by the function's own logic (for example "no primary CV") is
  fine. A syntax error or a missing function, table, column or type fails CI.

### Known legacy failures (important)

Production was built by hand in the SQL Editor, out of order, so 12 old
migrations cannot be replayed on an **empty** database (they reference things
that exist only in prod, such as `jobs.dedupe_key`). They are listed with
reasons in `infra/supabase/ci/known_legacy_failures.txt`. CI tolerates exactly
those and prints a warning for each. **Every other file, including every new
one, must apply cleanly.**

Rules for that list: it is frozen, never add a new migration to it (fix the
migration instead), and delete a line if CI reports that file now passes.
Because the replayed database differs from prod in those corners, a green run
means "the chain applies and the matching RPC resolves", not "identical to
prod". Verified schema parity still comes from the production checks below.

### Run it locally

You need Postgres 16 or newer with the `vector` extension, and the pg_cron stub
copied into the server's extension directory:

```bash
EXT=$(pg_config --sharedir)/extension
sudo cp infra/supabase/ci/pg_cron_stub/* "$EXT"/
export PGHOST=localhost PGUSER=postgres PGPASSWORD=postgres PGDATABASE=ci_scratch
createdb ci_scratch            # a throwaway database, never a real one
bash scripts/ci_apply_migrations.sh
```

Or with Docker, exactly as CI does it:

```bash
docker run -d --name pgci -e POSTGRES_PASSWORD=postgres -p 5432:5432 pgvector/pgvector:pg17
docker cp infra/supabase/ci/pg_cron_stub/pg_cron.control pgci:/usr/share/postgresql/17/extension/
docker cp infra/supabase/ci/pg_cron_stub/pg_cron--1.6.sql pgci:/usr/share/postgresql/17/extension/
PGHOST=127.0.0.1 PGUSER=postgres PGPASSWORD=postgres bash scripts/ci_apply_migrations.sh
```

If a new migration needs another Supabase-owned object, add the smallest stub
to `infra/supabase/ci/bootstrap.sql` in the same PR.

## Manual production apply (until automated)

CI never touches production. After a migration PR is merged, the owner applies
it by hand:

1. Open the Supabase dashboard for the **production** project, then **SQL Editor**.
2. Confirm the file is new: run
   `SELECT version, name FROM supabase_migrations.schema_migrations ORDER BY version DESC LIMIT 5;`
   and check the migration's `NNN_name` is not already there.
3. Paste the full contents of the migration file
   (`infra/supabase/migrations/NNN_name.sql`) and run it. Apply files in
   number order, one at a time, and stop at the first error.
4. Record it in the registry (same pattern as `scripts/backfill_136_138_in_registry.sql`):

   ```sql
   INSERT INTO supabase_migrations.schema_migrations (version, name)
   VALUES ('<YYYYMMDDHHMMSS>', 'NNN_name')
   ON CONFLICT (version) DO NOTHING;
   ```

   Use a timestamp later than the last row, for example today's date plus a
   time. The name is the file name without `.sql`.
5. Verify with the check described in the migration's own header comment, then
   confirm the registry row exists.
6. Never run `supabase db push` against production, and never edit a migration
   that has already been applied. Fix forward with a new numbered file.

Automating step 3 and 4 is a separate piece of work and is intentionally not
part of this CI.
