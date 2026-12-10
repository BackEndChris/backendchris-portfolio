#!/usr/bin/env bash
# Build the current commit twice without any cache and compare the contents of every regular file the app
# ships with: its code and assets (/srv/app) and its Python dependencies (/opt/venv).
# This does NOT promise identical image digests. Not compared: file times and ownership, image metadata,
# compiled .pyc files (they carry timestamps; derived from the compared sources), symlinks, and the operating
# system layer, which comes from the digest-pinned base image plus one `useradd`.
# To run the very same image again, use the same built image (or, once published, its registry digest).
set -euo pipefail
export MSYS_NO_PATHCONV=1
cd "$(dirname "$0")/.."
trap 'docker image rm -f portfolio-repro-a:$sha portfolio-repro-b:$sha >/dev/null 2>&1 || true' EXIT
sha="$(git rev-parse HEAD)"

manifest() {
  docker run --rm --entrypoint sh "$1" -c \
    'find /srv/app /opt/venv -type f ! -name "*.pyc" -print0 | sort -z | xargs -0 sha256sum'
}

a="$(IMAGE_REPO=portfolio-repro-a BUILD_ARGS=--no-cache scripts/build_image.sh 2>/dev/null)"
b="$(IMAGE_REPO=portfolio-repro-b BUILD_ARGS=--no-cache scripts/build_image.sh 2>/dev/null)"
first="$(manifest "$a")"
if ! diff <(echo "$first") <(manifest "$b"); then
  echo "FAIL: two builds of $sha differ" >&2
  exit 1
fi
echo "PASS two uncached builds of ${sha:0:12} contain the same $(wc -l <<<"$first") application and dependency files"
id() { docker image inspect -f '{{.Id}}' "$1"; }
if [ "$(id "$a")" = "$(id "$b")" ]; then
  echo "NOTE the two image IDs happen to be identical; this is not guaranteed"
else
  echo "NOTE the two image IDs differ, as expected: files match, image digests need not"
fi
