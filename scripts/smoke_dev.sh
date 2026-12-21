#!/usr/bin/env bash
# Container smoke test for the dev stack (source mounted; scripts/smoke_image.sh tests the shipped image). Uses a throwaway Compose project and tears it down.
# Checks: image builds, migrations and seed run inside the container (seed twice: second run adds nothing), app becomes Docker-healthy, /health 200, /ready 200, DB stopped => /ready 503 and
# /health still 200, DB restarted => /ready 200 again, process runs as a non-root user.
# Run from the repo root. Requires Docker and curl.
set -euo pipefail

cd "$(dirname "$0")/.."
[ -f .env ] || cp .env.example .env
C="docker compose -f compose.dev.yml -p portfolio-smoke"
cleanup() { $C down -v --remove-orphans >/dev/null 2>&1 || true; }
trap cleanup EXIT

fail() { echo "FAIL: $*" >&2; exit 1; }
code() { curl -s -o /dev/null -m 10 -w '%{http_code}' "http://127.0.0.1:8000$1" || true; }

# Uses the default dev ports: stop your own dev stack first, or Compose fails to bind them.
$C up -d --build --wait --wait-timeout 120
[ "$(code /health)" = 200 ] || fail "/health is not 200"
[ "$(code /ready)" = 503 ] || fail "/ready must be 503 before the migrations have run"
echo "PASS healthy stack: /health 200, /ready 503 until migrated"

$C exec -T app alembic upgrade head >/dev/null 2>&1 || fail "alembic upgrade head failed"
[ "$(code /ready)" = 200 ] || fail "/ready is not 200 after migrating"
echo "PASS migrations applied inside the container: /ready 200"

first="$($C exec -T app python -m app.seed apply)"
second="$($C exec -T app python -m app.seed apply)"
[[ "$second" == "inserted: 0, replaced: 0,"* ]] || fail "second seed run changed data: $second"
echo "PASS seed: first run '$first'; second run '$second'"

for path in / /about /projects /projects/pokemon /contact /robots.txt /sitemap.xml /static/og-image.png; do
  [ "$(code "$path")" = 200 ] || fail "$path is not 200"
done
[ "$(code /privacy)" = 308 ] || fail "/privacy does not redirect permanently"
[ "$(curl -s -o /dev/null -w '%{redirect_url}' http://127.0.0.1:8000/privacy)" = "http://127.0.0.1:8000/privacy-policy" ] ||
  fail "/privacy does not lead to /privacy-policy"
curl -s http://127.0.0.1:8000/ | grep -q 'href="/legal-notice"' || fail "the footer does not link to /legal-notice"
curl -s http://127.0.0.1:8000/de | grep -q 'href="/impressum"' || fail "the German footer does not link to /impressum"
curl -s http://127.0.0.1:8000/ | grep -q "RouteWise" || fail "home page does not show seeded content"
css="$(curl -s http://127.0.0.1:8000/ | grep -o '/assets/site.css?v=[0-9a-f]*')" || fail "stylesheet is not versioned"
curl -sf "http://127.0.0.1:8000$css" | grep -q "tailwindcss" || fail "built stylesheet is not served"
echo "PASS public pages, robots, sitemap and share image 200, seeded content shown, built stylesheet served"

uid="$($C exec -T app id -u)"
[ "$uid" != 0 ] || fail "app runs as root"
echo "PASS app runs as non-root uid $uid"

$C stop db >/dev/null
[ "$(code /health)" = 200 ] || fail "/health must stay 200 when the database is down"
[ "$(code /ready)" = 503 ] || fail "/ready must be 503 when the database is down"
echo "PASS database down: /health 200, /ready 503"

$C start db >/dev/null
for _ in $(seq 1 30); do [ "$(code /ready)" = 200 ] && break; sleep 2; done
[ "$(code /ready)" = 200 ] || fail "/ready did not recover after the database restarted"
echo "PASS database restarted: /ready 200"
