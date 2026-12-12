#!/usr/bin/env bash
# Roll the backend back to the image that was running before the last deploy,
# or to an explicit image/tag/digest.
#
# Usage:  scripts/deploy/rollback_backend.sh              # previous deploy
#         scripts/deploy/rollback_backend.sh sha-1a2b3c4  # a specific tag
#         scripts/deploy/rollback_backend.sh ghcr.io/kalumuso/zedapply-backend@sha256:...
#
# Env overrides: COMPOSE_DIR, SERVICE, CONTAINER, IMAGE_REPO, HEALTH_TIMEOUT, STATE_DIR
# (same defaults as deploy_backend.sh).
set -euo pipefail

COMPOSE_DIR="${COMPOSE_DIR:-$HOME/n8n-docker}"
SERVICE="${SERVICE:-zedcv-backend}"
CONTAINER="${CONTAINER:-$SERVICE}"
IMAGE_REPO="${IMAGE_REPO:-ghcr.io/kalumuso/zedapply-backend}"
HEALTH_TIMEOUT="${HEALTH_TIMEOUT:-180}"
STATE_DIR="${STATE_DIR:-$HOME/.zedapply-deploy}"

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck disable=SC1091
. "$SCRIPT_DIR/_compose_pin.sh"

log() { printf '[rollback] %s\n' "$*"; }
die() { printf '[rollback] ERROR: %s\n' "$*" >&2; exit 1; }

TARGET=""
if [ $# -ge 1 ]; then
  case "$1" in
    *[@/]*) TARGET="$1" ;;
    *) TARGET="$IMAGE_REPO:$1" ;;
  esac
  docker pull "$TARGET"
else
  [ -f "$STATE_DIR/previous" ] || die "no saved previous image in $STATE_DIR; pass a tag, e.g. sha-1a2b3c4"
  # shellcheck disable=SC1091
  . "$STATE_DIR/previous"
  if docker image inspect "$PREV_IMAGE_ID" >/dev/null 2>&1; then
    TARGET="$PREV_IMAGE_ID"
  elif [ -n "${PREV_DIGEST:-}" ]; then
    TARGET="$PREV_DIGEST"; docker pull "$TARGET"
  else
    die "previous image is gone and has no registry digest; pass a tag explicitly"
  fi
fi

# Name the version we roll back to in the compose file when we know its tag.
PIN_REF=""
if [ $# -ge 1 ] && [ "${TARGET#"$IMAGE_REPO":}" != "$TARGET" ]; then
  PIN_REF="$TARGET"
elif [ -n "${PREV_REF:-}" ] && [ "${PREV_REF#"$IMAGE_REPO":}" != "$PREV_REF" ] \
  && [ "$(docker image inspect -f '{{.Id}}' "$PREV_REF" 2>/dev/null)" = "${PREV_IMAGE_ID:-x}" ]; then
  PIN_REF="$PREV_REF"   # tag still points at the previous build
fi
if [ -n "$PIN_REF" ] && pin_compose_image "$PIN_REF"; then
  log "compose image set to $PIN_REF"
else
  COMPOSE_IMAGE="$(cd "$COMPOSE_DIR" && docker compose config --images "$SERVICE" 2>/dev/null | head -n1 || true)"
  [ -n "$COMPOSE_IMAGE" ] || die "could not read the image of service $SERVICE from $COMPOSE_DIR"
  log "WARNING: using $TARGET as $COMPOSE_IMAGE; compose will not name the running build (the previous tag no longer points at it)"
  docker tag "$TARGET" "$COMPOSE_IMAGE"
fi
( cd "$COMPOSE_DIR" && docker compose up -d --no-build --force-recreate "$SERVICE" )

deadline=$((SECONDS + HEALTH_TIMEOUT))
while [ "$SECONDS" -lt "$deadline" ]; do
  status="$(docker inspect -f '{{if .State.Health}}{{.State.Health.Status}}{{else}}{{.State.Status}}{{end}}' "$CONTAINER" 2>/dev/null || echo missing)"
  if [ "$status" = healthy ]; then log "rolled back; $CONTAINER is healthy"; exit 0; fi
  sleep 5
done
docker logs --tail 40 "$CONTAINER" 2>&1 || true
die "container not healthy after rollback within ${HEALTH_TIMEOUT}s"
