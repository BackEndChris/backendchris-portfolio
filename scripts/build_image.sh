#!/usr/bin/env bash
# Build the image for one commit: scripts/build_image.sh [git-ref]   (default HEAD)
# Only committed files go in, so a dirty checkout or a stray secret cannot. Prints the image name.
# Publishing it is a separate, owner-approved step.
set -euo pipefail

cd "$(dirname "$0")/.."
IMAGE_REPO="${IMAGE_REPO:-ghcr.io/backendchris/backendchris-portfolio}"
sha="$(git rev-parse --verify "${1:-HEAD}^{commit}")"
image="$IMAGE_REPO:$sha"

if docker image inspect "$image" >/dev/null 2>&1; then
  echo "$image already exists; a commit's tag is never rebuilt" >&2
else
  git archive --format=tar "$sha" |
    docker build --platform linux/amd64 -t "$image" \
      --label "org.opencontainers.image.revision=$sha" \
      --label "org.opencontainers.image.source=https://github.com/BackEndChris/backendchris-portfolio" \
      ${BUILD_ARGS:-} - >&2
fi
echo "$image"
