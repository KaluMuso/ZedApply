#!/usr/bin/env bash
# Shared helper (sourced by deploy_backend.sh and rollback_backend.sh).
# Makes the compose file name the image that is actually running, instead of
# re-tagging a new image under the old tag (which made `image:` lie about the
# running version and could send a later rollback to the wrong build).

compose_file() {
  local f
  for f in "$COMPOSE_DIR/docker-compose.yml" "$COMPOSE_DIR/compose.yaml"; do
    [ -f "$f" ] && { echo "$f"; return 0; }
  done
  return 1
}

# pin_compose_image REF   e.g. ghcr.io/kalumuso/zedapply-backend:sha-b2230cb
# Rewrites the `image: $IMAGE_REPO:<tag>` line (backup kept as *.bak-deploy).
# Returns 1 if no such line exists (caller falls back to the old re-tag).
pin_compose_image() {
  local ref="$1" file
  file="$(compose_file)" || return 1
  grep -qE "^[[:space:]]+image:[[:space:]]*${IMAGE_REPO}:" "$file" || return 1
  cp "$file" "$file.bak-deploy"
  sed -i -E "s|^([[:space:]]+image:[[:space:]]*)${IMAGE_REPO}:[^[:space:]#]+|\1${ref}|" "$file"
  grep -qF "image: ${ref}" "$file" || { cp "$file.bak-deploy" "$file"; return 1; }
}
