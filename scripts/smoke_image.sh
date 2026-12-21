#!/usr/bin/env bash
# Smoke test of the image that ships: no source mounts, no command override, production defaults.
# Uses a throwaway Compose project on 127.0.0.1:18000 and tears it down.
# Run from the repo root. Requires Docker and curl.
set -euo pipefail

cd "$(dirname "$0")/.."
C="docker compose -f compose.smoke.yml"
cleanup() { $C down -v --remove-orphans >/dev/null 2>&1 || true; }
trap cleanup EXIT

BASE=http://127.0.0.1:18000
fail() { echo "FAIL: $*" >&2; $C logs --tail 30 app >&2 || true; exit 1; }
code() { curl -s -o /dev/null -m 10 -w '%{http_code}' "$BASE$1" || true; }
page() { curl -s -m 10 "$BASE$1"; }
sql() { $C exec -T db psql -v ON_ERROR_STOP=1 -U portfolio -d portfolio_smoke -qtAc "$1"; }

$C build app

# Without SITE_URL the image must refuse to start, and must not print the database password while doing so.
if output="$($C run --rm --no-deps app env -u SITE_URL python -c \
  'from app.config import get_settings; get_settings()' 2>&1)"; then
  fail "the image accepted a missing SITE_URL"
fi
grep -q "https:// origin in production" <<<"$output" || fail "unexpected startup error: $output"
grep -q "smoke-only-not-a-secret" <<<"$output" && fail "the startup error contains the database password"
echo "PASS production is the default: refuses to start without SITE_URL, password not printed"

$C up -d --wait --wait-timeout 120
[ -z "$(docker inspect -f '{{range .Mounts}}{{.Destination}} {{end}}' "$($C ps -q app)")" ] ||
  fail "the app container has mounts"
echo "PASS app is Docker-healthy with no mounts"

[ "$(code /health)" = 200 ] || fail "/health is not 200"
[ "$(code /ready)" = 503 ] || fail "/ready must be 503 before the migrations have run"
echo "PASS unmigrated database: /health 200, /ready 503"

$C exec -T app alembic upgrade head >/dev/null 2>&1 || fail "alembic upgrade head failed"
[ "$(code /ready)" = 200 ] || fail "/ready is not 200 after migrating"
first="$($C exec -T app python -m app.seed apply)"
second="$($C exec -T app python -m app.seed apply)"
[[ "$second" == "inserted: 0, replaced: 0,"* ]] || fail "second seed run changed data: $second"
echo "PASS migrations and seed from the image: '$first', then '$second'"

paths="/ /about /projects /projects/pokemon /projects/routewise /contact /robots.txt /sitemap.xml"
for path in $paths /static/og-image.png; do
  [ "$(code "$path")" = 200 ] || fail "$path is not 200"
done
[ "$(code /admin)" = 404 ] && [ "$(code /admin/login)" = 404 ] || fail "the admin panel must be off without a key"
[ "$(code /privacy)" = 308 ] || fail "/privacy does not redirect permanently"
[ "$(curl -s -o /dev/null -w '%{redirect_url}' "$BASE/privacy")" = "$BASE/privacy-policy" ] || fail "/privacy does not lead to /privacy-policy"
[ "$(curl -s -I -o /dev/null -w '%{http_code}' "$BASE/")" = 200 ] || fail "HEAD / is not 200"
home="$(page /)"
grep -q "RouteWise" <<<"$home" || fail "home page does not show the seeded projects"
grep -q '<link rel="canonical" href="https://smoke.example.test/">' <<<"$home" || fail "wrong canonical URL"
css="$(grep -o '/assets/site.css?v=[0-9a-f]*' <<<"$home")" || fail "stylesheet is not versioned"
page "$css" | grep -q "project-grid" || fail "built stylesheet is not served"
curl -s -I "$BASE$css" | grep -qi '^content-type: text/css' || fail "stylesheet is not served as CSS"
served="$(page "$css" | sha256sum | cut -c1-12)"
[ "${css##*=}" = "$served" ] || fail "stylesheet version ${css##*=} does not match its content $served"
[ "$(code /assets/missing.css)" = 404 ] || fail "a missing asset must be 404"
[ "$(curl -sL -o /dev/null -w '%{http_code}' "$BASE/assets/")" = 404 ] || fail "/assets/ must end in 404"
page /about | grep -q "Experience has not been added" && fail "production shows an empty-section placeholder"
echo "PASS public pages, seeded content, https canonical, built stylesheet, no empty-section placeholders"

if report="$($C exec -T app python -m app.release)"; then
  fail "the release check passed on placeholder content"
fi
grep -q "page / shows" <<<"$report" || fail "release check did not run as expected: $report"
echo "PASS release check refuses placeholder content: $(tail -1 <<<"$report")"

uid="$($C exec -T app id -u)"
[ "$uid" != 0 ] || fail "app runs as root"
echo "PASS app runs as non-root uid $uid"

# Rollback compatibility: a newer schema must still be ready; a missing column must not.
sql "CREATE TABLE from_a_newer_release (id int); ALTER TABLE project ADD COLUMN added_later text"
[ "$(code /ready)" = 200 ] || fail "/ready rejects a newer, backward-compatible schema"
sql "ALTER TABLE project RENAME COLUMN image TO image_gone"
[ "$(code /ready)" = 503 ] || fail "/ready accepts a schema that lacks a required column"
sql "ALTER TABLE project RENAME COLUMN image_gone TO image"
echo "PASS readiness: newer schema 200, missing column 503"

$C stop db >/dev/null
[ "$(code /health)" = 200 ] || fail "/health must stay 200 when the database is down"
[ "$(code /ready)" = 503 ] || fail "/ready must be 503 when the database is down"
echo "PASS database down: /health 200, /ready 503"
