#!/usr/bin/env bash
# Deploy a GHCR backend image on the server, with smoke test + auto-rollback.
#
# Usage:  scripts/deploy/deploy_backend.sh [TAG]      (default TAG: latest)
#   e.g.  scripts/deploy/deploy_backend.sh sha-1a2b3c4
#
# The script rewrites the compose `image:` line to the tag it deploys, so the
# compose file always names the running version.
# Prerequisite (one time): the compose service uses
#   image: ghcr.io/kalumuso/zedapply-backend:<any tag>   (no `build:`)
# See docs/DEPLOY_PIPELINE.md.
#
# Env overrides:
#   COMPOSE_DIR      (~/n8n-docker)                     dir with docker-compose.yml
#   SERVICE          (zedcv-backend)                    compose service name
#   CONTAINER        (= SERVICE)                        container_name
#   ENV_FILE         (~/zedcv/apps/backend/.env)        backend env file
#   IMAGE_REPO       (ghcr.io/kalumuso/zedapply-backend)
#   HEALTH_TIMEOUT   (180)                              seconds to wait for healthy
#   STATE_DIR        (~/.zedapply-deploy)               rollback state
set -euo pipefail
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

TAG="${1:-latest}"
COMPOSE_DIR="${COMPOSE_DIR:-$HOME/n8n-docker}"
SERVICE="${SERVICE:-zedcv-backend}"
CONTAINER="${CONTAINER:-$SERVICE}"
ENV_FILE="${ENV_FILE:-$HOME/zedcv/apps/backend/.env}"
IMAGE_REPO="${IMAGE_REPO:-ghcr.io/kalumuso/zedapply-backend}"
HEALTH_TIMEOUT="${HEALTH_TIMEOUT:-180}"
STATE_DIR="${STATE_DIR:-$HOME/.zedapply-deploy}"
IMAGE="$IMAGE_REPO:$TAG"

# shellcheck disable=SC1091
. "$SCRIPT_DIR/_compose_pin.sh"

log() { printf '[deploy] %s\n' "$*"; }
die() { printf '[deploy] ERROR: %s\n' "$*" >&2; exit 1; }

[ -f "$COMPOSE_DIR/docker-compose.yml" ] || [ -f "$COMPOSE_DIR/compose.yaml" ] || die "no compose file in $COMPOSE_DIR"
[ -f "$ENV_FILE" ] || die "env file not found: $ENV_FILE"
mkdir -p "$STATE_DIR"

# 1. Remember what is running now (for rollback).
PREV_IMAGE_ID="$(docker inspect -f '{{.Image}}' "$CONTAINER" 2>/dev/null || true)"
PREV_REF="$(docker inspect -f '{{.Config.Image}}' "$CONTAINER" 2>/dev/null || true)"
if [ -n "$PREV_IMAGE_ID" ]; then
  # Pin the previous image with a local tag so it survives pruning and a new pull of :latest.
  docker tag "$PREV_IMAGE_ID" "$IMAGE_REPO:rollback" || true
  PREV_DIGEST="$(docker inspect -f '{{index .RepoDigests 0}}' "$PREV_IMAGE_ID" 2>/dev/null || true)"
  {
    echo "PREV_IMAGE_ID=$PREV_IMAGE_ID"
    echo "PREV_REF=$PREV_REF"
    echo "PREV_DIGEST=$PREV_DIGEST"
  } > "$STATE_DIR/previous"
  log "currently running: ${PREV_DIGEST:-$PREV_IMAGE_ID} (ref ${PREV_REF:-?}); saved for rollback"
else
  log "no running container found; rollback not possible for this deploy"
fi

# 2. Pull.
log "pulling $IMAGE"
docker pull "$IMAGE"

# 3. Smoke test: the app must import with the production env.
log "smoke test: import main"
if ! docker run --rm --env-file "$ENV_FILE" --entrypoint python "$IMAGE" -c "import main"; then
  die "smoke test failed; running container left untouched"
fi

# 4. Recreate. Name the new version in the compose file (image: ...:sha-xxxx) so the
#    file always says what is running. If the compose file has no editable
#    `image: IMAGE_REPO:tag` line, fall back to re-tagging under the compose ref.
if [ "$TAG" = latest ]; then
  log "WARNING: deploying :latest; pass an explicit sha-xxxxxxx tag so compose names the running version"
fi
if pin_compose_image "$IMAGE"; then
  log "compose image set to $IMAGE (backup: docker-compose.yml.bak-deploy)"
else
  COMPOSE_IMAGE="$(cd "$COMPOSE_DIR" && docker compose config --images "$SERVICE" 2>/dev/null | head -n1 || true)"
  if [ -n "$COMPOSE_IMAGE" ] && [ "$COMPOSE_IMAGE" != "$IMAGE" ]; then
    log "WARNING: could not edit compose; tagging $IMAGE as $COMPOSE_IMAGE (compose will NOT name the running version)"
    docker tag "$IMAGE" "$COMPOSE_IMAGE"
  fi
fi
log "recreating $SERVICE"
( cd "$COMPOSE_DIR" && docker compose up -d --no-build --force-recreate "$SERVICE" )

# 5. Wait for healthy.
wait_healthy() {
  local deadline=$((SECONDS + HEALTH_TIMEOUT)) status
  while [ "$SECONDS" -lt "$deadline" ]; do
    status="$(docker inspect -f '{{if .State.Health}}{{.State.Health.Status}}{{else}}{{.State.Status}}{{end}}' "$CONTAINER" 2>/dev/null || echo missing)"
    case "$status" in
      healthy) return 0 ;;
      running) # no healthcheck defined
        docker exec "$CONTAINER" python -c "import httpx; httpx.get('http://localhost:8000/api/v1/health').raise_for_status()" >/dev/null 2>&1 && return 0 ;;
      exited|dead|missing) return 1 ;;
    esac
    sleep 5
  done
  return 1
}

log "waiting up to ${HEALTH_TIMEOUT}s for healthy"
if wait_healthy; then
  NEW_DIGEST="$(docker inspect -f '{{index .RepoDigests 0}}' "$IMAGE" 2>/dev/null || true)"
  echo "$NEW_DIGEST" > "$STATE_DIR/current"
  log "SUCCESS: $IMAGE is healthy (${NEW_DIGEST:-no digest})"
  exit 0
fi

# 6. Auto-rollback.
log "UNHEALTHY. Recent logs:"
docker logs --tail 40 "$CONTAINER" 2>&1 || true
if [ -z "$PREV_IMAGE_ID" ]; then
  die "unhealthy and no previous image to roll back to"
fi
log "rolling back to previous image"
if COMPOSE_DIR="$COMPOSE_DIR" SERVICE="$SERVICE" CONTAINER="$CONTAINER" IMAGE_REPO="$IMAGE_REPO" \
   HEALTH_TIMEOUT="$HEALTH_TIMEOUT" STATE_DIR="$STATE_DIR" "$SCRIPT_DIR/rollback_backend.sh"; then
  die "deploy of $IMAGE failed; rolled back to previous image (service is up)"
fi
die "deploy failed AND rollback failed; manual intervention needed"
