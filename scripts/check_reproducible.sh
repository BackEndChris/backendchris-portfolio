#!/usr/bin/env bash
# Build the current commit twice without any cache and compare every file the app ships with.
# Compiled .pyc files are left out: they carry timestamps and are derived from the compared sources.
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
echo "PASS two uncached builds of ${sha:0:12} contain the same $(wc -l <<<"$first") files"
