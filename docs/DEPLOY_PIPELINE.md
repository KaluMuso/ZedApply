# Backend deploy pipeline (GitHub Actions -> GHCR -> server)

Plain-English guide for the owner. The backend image is no longer built on the
production server. GitHub builds it (for both Intel/AMD and ARM servers) and
stores it in GitHub Container Registry (GHCR). The server only downloads it,
which takes about a minute instead of 25 minutes and does not starve the live site.

## 1. How a merge becomes a new image

1. You merge a PR into `master` that changes anything under `apps/backend/`.
2. The workflow `.github/workflows/backend-image.yml` starts by itself.
3. Job `backend-tests` runs the backend tests. If they fail, nothing is built.
4. Job `build-and-push` builds `apps/backend` for `linux/amd64` and `linux/arm64`
   and pushes `ghcr.io/kalumuso/zedapply-backend` with two tags:
   - `latest` (moves with every master build)
   - `sha-<7 chars of the commit>` (permanent, use it to roll back)
5. You can also run it by hand: GitHub -> Actions -> "Backend image" -> Run workflow.

Nothing reaches the live server until you run the deploy script (section 3).

## 2. One-time server setup

Do this once, on the current server and again on the new Ampere A1 server.

**a) Let the server download the image.** Pick one:
- Easiest: make the package public. GitHub -> your profile -> Packages ->
  `zedapply-backend` -> Package settings -> Danger Zone -> Change visibility -> Public.
  (The repo is public, so the code is already visible.) Your secrets are not in the image;
  they come from `.env` at run time.
- Or keep it private: create a classic token with only `read:packages`
  (GitHub -> Settings -> Developer settings -> Personal access tokens -> Tokens (classic)),
  then on the server: `echo TOKEN | docker login ghcr.io -u KaluMuso --password-stdin`.

**b) Change the compose file.** Edit `~/n8n-docker/docker-compose.yml`. In the
`zedcv-backend` service, delete the `build:` block and put in its place:

```yaml
    image: ghcr.io/kalumuso/zedapply-backend:latest
```

Keep everything else (container_name, `mem_limit: 450m`, command, env_file). Save a
copy first: `cp docker-compose.yml docker-compose.yml.bak`.

**c) Get the scripts onto the server.** `cd ~/zedcv && git pull origin master`
(they live in `~/zedcv/scripts/deploy/`). Docker Compose v2 is required (`docker compose`).

## 3. Deploying

On the server:

```bash
~/zedcv/scripts/deploy/deploy_backend.sh            # deploys :latest
~/zedcv/scripts/deploy/deploy_backend.sh sha-1a2b3c4  # deploys an exact build
```

What it does, in order:
1. Remembers the image that is running now (so it can go back).
2. Downloads the new image.
3. Smoke test: starts a throwaway container with your real `.env` and runs `import main`.
   If this fails, the live container is not touched.
4. Recreates the `zedcv-backend` container.
5. Waits (up to 180 s) for Docker to report it healthy.
6. If it is not healthy, it automatically rolls back to the previous image and exits with an error.

Afterwards you can still run the checks from DEPLOY.md
(`docker exec zedcv-backend python scripts/production_readiness_audit.py` and the `/health` curl).

Settings can be changed with environment variables, for example
`COMPOSE_DIR=/srv/stack HEALTH_TIMEOUT=300 ./deploy_backend.sh`. Defaults:
`COMPOSE_DIR=~/n8n-docker`, `SERVICE=zedcv-backend`, `ENV_FILE=~/zedcv/apps/backend/.env`,
`IMAGE_REPO=ghcr.io/kalumuso/zedapply-backend`, `HEALTH_TIMEOUT=180`.

## 4. Rolling back

```bash
~/zedcv/scripts/deploy/rollback_backend.sh               # back to what ran before the last deploy
~/zedcv/scripts/deploy/rollback_backend.sh sha-1a2b3c4   # back to a specific earlier build
```

Find older `sha-...` tags at GitHub -> repo -> Packages -> `zedapply-backend`.
Rollback only changes the backend code. Database migrations are never undone; fix
forward with a new migration. Frontend (Vercel) is rolled back separately in Vercel.

## 5. Moving to the ARM (Ampere A1) server

The image is multi-arch, so the same tag works unchanged on ARM. On the new server:
install Docker, do the setup in section 2, put the same `.env` in place, and run the deploy script.

## 6. Protecting `master` (so broken code cannot be merged)

I have not applied this. Required checks (these are the exact job names from the `CI` workflow):
`backend-test`, `frontend-test`, `frontend-build`, `backend-docker`.

Do not require `guards` (drift-guards) yet: it currently fails on master
(see "Known issues" below). Add it after that is fixed. The path-filtered
workflows (Frontend tests, E2E, Migration guard) are skipped on some PRs, so a
required check from them would block those PRs forever; leave them optional.

**With clicks:**
1. GitHub -> repo `KaluMuso/ZedApply` -> Settings -> Branches.
2. Under "Branch protection rules" click "Add branch protection rule" (or Rulesets -> New ruleset -> New branch ruleset, target `master`).
3. Branch name pattern: `master`.
4. Tick "Require a pull request before merging".
5. Tick "Require status checks to pass before merging", then "Require branches to be up to date before merging".
6. In the search box add: `backend-test`, `frontend-test`, `frontend-build`, `backend-docker`.
   (A check only appears in the search after it has run once in the last week.)
7. Optional: tick "Do not allow bypassing the above settings" to apply it to you as well.
8. Click Create / Save changes.

**With the command line** (needs an admin token; `gh auth login` first):

```bash
gh api -X PUT repos/KaluMuso/ZedApply/branches/master/protection --input - <<'JSON'
{
  "required_status_checks": {
    "strict": true,
    "contexts": ["backend-test", "frontend-test", "frontend-build", "backend-docker"]
  },
  "enforce_admins": false,
  "required_pull_request_reviews": {
    "required_approving_review_count": 0
  },
  "restrictions": null
}
JSON
```

`required_approving_review_count: 0` means a PR is required but no second reviewer
(you are a solo founder). `enforce_admins: false` lets you bypass in an emergency;
set it to `true` to forbid that.

## 7. Known issues found while setting this up

- `drift-guards` / `guards` fails on master: `openapi-ts-guard` reports two TypeScript
  fields missing from the OpenAPI schemas: `AdminNotificationCreateResponse.segment_value`
  and `Job.requires_zaqa` (`apps/frontend/src/lib/api.ts`). This is a product-code/spec
  mismatch, not a CI config problem. Fix by updating `docs/openapi.yaml`/backend
  schemas (or the allowlist `scripts/ci_openapi_ts_guard_allowlist.yml`).
- The backend emits a "Duplicate Operation ID get_growth_insights..." warning (harmless for now).
- `CI` runs a plain amd64 `docker build` of the backend (`backend-docker`). The new
  workflow builds both architectures only after merge.
