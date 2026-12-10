#!/usr/bin/env bash
# Rehearse deployment, failures and rollback in disposable Docker resources, all named portfolio-rehearsal*.
#
#   scripts/rehearse_deploy.sh              previous release = merge base with origin/main
#   PREVIOUS_REF=<ref> scripts/rehearse_deploy.sh
#
# Deploys committed code only: commit before running. Needs Docker, git, curl, a free 127.0.0.1:18080 and
# a free 172.30.0.0/24 subnet.
set -Eeuo pipefail
trap 'echo "FAIL: unexpected error at line $LINENO" >&2' ERR
export MSYS_NO_PATHCONV=1
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"

export IMAGE_REPO=portfolio-rehearsal COMPOSE_PROJECT_NAME=portfolio-rehearsal
export APP_CONTAINER_NAME=portfolio-rehearsal-app WEB_NETWORK=portfolio-rehearsal-web
export DB_VOLUME=portfolio-rehearsal-db VERIFY_TIMEOUT=45
APP=$APP_CONTAINER_NAME
DBC=portfolio-rehearsal-portfolio-db-1
CADDY=portfolio-rehearsal-caddy
CADDY_IMAGE=caddy:2.10.2-alpine

for leftover in "docker volume inspect $DB_VOLUME" "docker network inspect $WEB_NETWORK" "docker inspect $APP"; do
  ! $leftover >/dev/null 2>&1 || { echo "leftovers of an earlier rehearsal exist ($leftover); remove them first" >&2; exit 1; }
done

work="$(mktemp -d)"
cleanup() {
  docker rm -f $CADDY >/dev/null 2>&1 || true
  (cd "$work" && IMAGE_TAG=cleanup docker compose --env-file .env down -v --remove-orphans) >/dev/null 2>&1 || true
  docker volume rm $DB_VOLUME >/dev/null 2>&1 || true
  docker network rm $WEB_NETWORK >/dev/null 2>&1 || true
  docker images --format '{{.Repository}}:{{.Tag}}' "$IMAGE_REPO" | while read -r i; do docker rmi -f "$i" >/dev/null 2>&1 || true; done
  rm -rf "$work"
}
trap cleanup EXIT

output=""
fail() {
  echo "FAIL: $*" >&2
  echo "$output" | tail -n 40 >&2
  exit 1
}
pass() { echo "PASS $*"; }
deploy() { (cd "$work" && scripts/deploy.sh "$@"); }
expect() { # expect <exit code> <deploy arguments...>
  local want="$1" got=0
  shift
  output="$(deploy "$@" 2>&1)" || got=$?
  [ "$got" = "$want" ] || fail "deploy.sh $* exited $got, expected $want"
}
said() { grep -q -- "$1" <<<"$output" || fail "expected the output to say: $1"; }
dc() { (cd "$work" && IMAGE_TAG="$(cat state/current)" docker compose --env-file .env "$@"); }
sql() { docker exec $DBC psql -v ON_ERROR_STOP=1 -U postgres -d portfolio_db -qtAc "$1"; }
running() { docker inspect -f '{{.Config.Image}}' $APP | cut -d: -f2; }
recorded() { cat "$work/state/$1"; }
http() { curl -s -m 10 "http://127.0.0.1:18080$1"; }
# No "-o /dev/null": with path conversion off, Windows curl cannot open it.
status() { { curl -s -m 10 -w '\n%{http_code}' "http://127.0.0.1:18080$1" || true; } | tail -n 1; }
head_of() { curl -sI -m 10 "http://127.0.0.1:18080$1" | tr -d '\r' | tr '[:upper:]' '[:lower:]'; }
content() { sql "SELECT (SELECT value FROM content_slot WHERE key='headline'), (SELECT count(*) FROM project), (SELECT count(*) FROM skill)"; }

# --- images -------------------------------------------------------------------------------------------
NEW="$(git rev-parse HEAD)"
PREV="$(git rev-parse "${PREVIOUS_REF:-$(git merge-base origin/main HEAD)}^{commit}")"
[ "$PREV" != "$NEW" ] || PREV="$(git rev-parse HEAD^1)"
echo "previous release ${PREV:0:12}, new release ${NEW:0:12}"
scripts/build_image.sh "$PREV" >/dev/null 2>&1 || fail "building the previous release"
scripts/build_image.sh "$NEW" >/dev/null 2>&1 || fail "building the new release"

# Variants of the new release, each broken (or changed) in one way. Their "commit" is made up.
derive() { # derive <name> <dockerfile instructions>
  local sha
  sha="$(printf '%s' "$1" | sha1sum | cut -c1-40)"
  printf 'FROM %s:%s\nUSER root\n%s\nUSER app\n' "$IMAGE_REPO" "$NEW" "$2" |
    docker build -q -t "$IMAGE_REPO:$sha" --label "org.opencontainers.image.revision=$sha" - >/dev/null ||
    fail "building the $1 variant" >&2
  echo "$sha"
}
head_revision="$(docker run --rm "$IMAGE_REPO:$NEW" python -c \
  'from alembic.config import Config; from alembic.script import ScriptDirectory; print(ScriptDirectory.from_config(Config("alembic.ini")).get_current_head())' | tr -d '\r')"
migration() { # migration <revision> <upgrade statements>
  printf "RUN printf 'from alembic import op\\\\nrevision = \"%s\"\\\\ndown_revision = \"%s\"\\\\n\\\\ndef upgrade():\\\\n%s' > migrations/versions/%s_rehearsal.py" \
    "$1" "$head_revision" "$2" "$1"
}
CRASH="$(derive crash 'RUN rm app/main.py')"
UNREADY="$(derive unready "RUN sed -i 's/^    image: Mapped.*/&\\n    not_migrated: Mapped[str | None] = mapped_column(String(10))/' app/models.py")"
BADPAGE="$(derive badpage "RUN echo '{{ missing.attribute }}' > app/templates/pages/home.html")"
BADMIGRATION="$(derive badmigration "$(migration 9999 '    op.execute("CREATE TABLE half_done (id int)")\n    op.execute("SELECT 1/0")\n')")"
NEWER="$(derive newer "$(migration 9998 '    op.execute("ALTER TABLE project ADD COLUMN added_later text")\n    op.execute("CREATE TABLE added_later (id int)")\n')")"

# --- the deploy directory, as on the server -------------------------------------------------------------
mkdir -p "$work/scripts" "$work/deploy" "$work/caddy"
cp compose.yml "$work/"
cp deploy/db-init.sh "$work/deploy/"
cp scripts/deploy.sh "$work/scripts/"
cp deploy/rehearsal.Caddyfile "$work/caddy/Caddyfile"
password() { od -An -N24 -tx1 /dev/urandom | tr -d ' \n'; }
printf 'SITE_URL=https://rehearsal.example.test\nPOSTGRES_PASSWORD=%s\nAPP_DB_PASSWORD=%s\n' "$(password)" "$(password)" >"$work/.env"
chmod 600 "$work/.env"

# --- refusals that must change nothing ------------------------------------------------------------------
expect 1 latest
said "not a full commit sha"
expect 1 "$NEW" --init
said "network '$WEB_NETWORK' does not exist"
docker network create --subnet 172.30.0.0/24 --ip-range 172.30.0.128/25 $WEB_NETWORK >/dev/null ||
  fail "cannot create the rehearsal network; is 172.30.0.0/24 in use?"
expect 1 "$NEW"
said "Only a first deployment (--init)"
mv "$work/.env" "$work/env.good"
expect 1 "$NEW" --init
said ".env is missing"
grep -v '^SITE_URL=' "$work/env.good" >"$work/.env" && chmod 600 "$work/.env"
expect 1 "$NEW" --init
said "SITE_URL"
{ cat "$work/env.good"; echo "# CHANGE-ME"; } >"$work/.env"
expect 1 "$NEW" --init
said "CHANGE-ME"
mv "$work/env.good" "$work/.env"
sed 's/^APP_DB_PASSWORD=.*/APP_DB_PASSWORD=has$dollar/' "$work/.env" >"$work/env.bad"
mv "$work/.env" "$work/env.good" && mv "$work/env.bad" "$work/.env" && chmod 600 "$work/.env"
expect 1 "$NEW" --init
said "only letters and digits"
mv "$work/env.good" "$work/.env"
expect 1 0000000000000000000000000000000000000000 --init
said "neither here nor can it be pulled"
! docker volume inspect $DB_VOLUME >/dev/null 2>&1 || fail "a refused deploy created the database volume"
pass "unsafe input refused before anything changed: bad tag, no network, no volume, bad .env, unknown image"

# --- a first deployment that fails leaves nothing running -------------------------------------------------
expect 1 "$CRASH" --init
said "stopped the unverified first release"
[ "$(docker inspect -f '{{.State.Running}}' $APP)" = false ] || fail "the broken first release is still running"
[ ! -e "$work/state/current" ] || fail "a failed release was recorded"
(cd "$work" && IMAGE_TAG="$CRASH" docker compose --env-file .env down) >/dev/null 2>&1
docker volume rm $DB_VOLUME >/dev/null
pass "failed first deployment: app stopped, nothing recorded"

# --- first deployment of the previous release ----------------------------------------------------------------
expect 0 "$PREV" --init
[ "$(running)" = "$PREV" ] && [ "$(recorded current)" = "$PREV" ] || fail "previous release not recorded"
mkdir -p "$work/caddy"
docker create --name $CADDY --network $WEB_NETWORK --ip 172.30.0.2 -p 127.0.0.1:18080:80 $CADDY_IMAGE >/dev/null
tar -C "$work/caddy" -cf - Caddyfile | docker cp - $CADDY:/etc/caddy/
docker start $CADDY >/dev/null
for _ in $(seq 1 30); do [ "$(status /ready)" = 200 ] && break; sleep 1; done
[ "$(status /ready)" = 200 ] || fail "not reachable through Caddy"
http / | grep -q "RouteWise" || fail "seeded content not served"
pass "first deployment: migrated, seeded, serving through Caddy"

inspect() { docker inspect -f "$1" $APP; }
[ "$(inspect '{{range $p, $b := .NetworkSettings.Ports}}{{if $b}}{{$p}}{{end}}{{end}}')" = "" ] || fail "the app publishes ports"
[ "$(docker inspect -f '{{range $p, $b := .NetworkSettings.Ports}}{{if $b}}{{$p}}{{end}}{{end}}' $DBC)" = "" ] || fail "the database publishes ports"
[ "$(inspect '{{.HostConfig.Memory}} {{.HostConfig.NanoCpus}} {{.HostConfig.PidsLimit}} {{.HostConfig.ReadonlyRootfs}}')" = "268435456 500000000 128 true" ] || fail "app limits"
[ "$(docker inspect -f '{{.HostConfig.Memory}} {{.HostConfig.NanoCpus}}' $DBC)" = "536870912 1000000000" ] || fail "database limits"
[ "$(docker exec $APP id -u)" = 10001 ] || fail "the app does not run as its unprivileged user"
[ "$(docker network inspect -f '{{.Internal}}' portfolio-rehearsal_backend)" = true ] || fail "database network is not internal"
docker network inspect -f '{{range .Containers}}{{.Name}} {{end}}' $WEB_NETWORK | grep -q "portfolio-db" && fail "database is on the shared network"
[ "$(sql "SELECT rolsuper OR rolcreatedb OR rolcreaterole FROM pg_roles WHERE rolname='portfolio_app'")" = f ] || fail "the app role is privileged"
[ "$(sql "SELECT tableowner FROM pg_tables WHERE tablename='project'")" = portfolio_app ] || fail "migrations did not run as the app role"
docker inspect -f '{{json .Config.Env}}' $APP | grep -q POSTGRES_PASSWORD && fail "the app received the superuser password"
pass "no published ports, limits applied, read-only non-root app, private database, unprivileged database role"

expect 1 "$PREV" --init
said "only for the first deployment"
pass "--init refused once a release is recorded"

# --- edits made after the seed, as the admin panel will make them ------------------------------------------
sql "UPDATE content_slot SET value='Edited by the owner' WHERE key='headline';
     DELETE FROM project WHERE slug='larp-finance';
     INSERT INTO skill (name, category) VALUES ('Added by the owner', 'Data')"
edited="$(content)"

# --- an upgrade ---------------------------------------------------------------------------------------------
expect 0 "$NEW"
said "backup written to"
[ "$(running)" = "$NEW" ] && [ "$(recorded previous)" = "$PREV" ] || fail "release history wrong after upgrade"
[ "$(content)" = "$edited" ] || fail "the upgrade changed content"
http / | grep -q "Edited by the owner" || fail "edited content not served"
headers="$(head_of /)"
for name in content-security-policy x-content-type-options referrer-policy x-frame-options strict-transport-security cache-control; do
  [ "$(grep -c "^$name:" <<<"$headers")" = 1 ] || fail "header $name is not sent exactly once through Caddy: $headers"
done
grep -q "^server:" <<<"$headers" && fail "a Server header is sent"
css="$(http / | grep -o '/assets/site.css?v=[0-9a-f]*')"
grep -q "^cache-control: public, max-age=31536000, immutable" <<<"$(head_of "$css")" ||
  fail "versioned stylesheet is not cached"
pass "upgrade: backup taken, edits and deletions preserved, each header once through Caddy"

curl -s -H "X-Forwarded-For: 203.0.113.9" "http://127.0.0.1:18080/privacy?via=caddy" >/dev/null
docker run --rm --network $WEB_NETWORK "$IMAGE_REPO:$NEW" python -c \
  'import urllib.request as u; u.urlopen(u.Request("http://portfolio-app:8000/privacy?via=other", headers={"X-Forwarded-For": "203.0.113.9"}))'
sleep 1
logs="$(docker logs $APP 2>&1)"
grep 'via=caddy' <<<"$logs" | grep -qv '172\.30\.0\.2:' || fail "the visitor address behind Caddy is not used"
grep 'via=other' <<<"$logs" | grep -q '203\.0\.113\.9' && fail "a forwarded address was trusted from a container that is not Caddy"
grep -q 'via=other' <<<"$logs" || fail "direct request not logged"
pass "forwarded client address trusted from Caddy's address only"

# --- failures during a deployment ---------------------------------------------------------------------------
unchanged() { # the release that was serving still is, with its record and content
  [ "$(running)" = "$NEW" ] && [ "$(recorded current)" = "$NEW" ] && [ "$(recorded previous)" = "$PREV" ] ||
    fail "$1: release changed"
  [ "$(status /ready)" = 200 ] && [ "$(status /)" = 200 ] || fail "$1: site not serving"
  [ "$(content)" = "$edited" ] || fail "$1: content changed"
}
revision="$(sql 'SELECT version_num FROM alembic_version')"
expect 1 "$BADMIGRATION"
said "migration failed"
said "division by zero"
[ "$(sql 'SELECT version_num FROM alembic_version')" = "$revision" ] || fail "failed migration moved the revision"
[ "$(sql "SELECT to_regclass('half_done') IS NULL")" = t ] || fail "failed migration left a table behind"
unchanged "failed migration"
pass "failed migration: rolled back as a whole, old release never stopped"

for case in "crash:$CRASH:keeps restarting" "unready:$UNREADY:/ready: HTTP Error 503" "badpage:$BADPAGE:/: HTTP Error 500"; do
  IFS=: read -r name sha reason <<<"$case"
  expect 1 "$sha"
  said "restored: $NEW is serving again"
  [ "$name" = crash ] || said "FAILED: $sha"
  unchanged "$name release"
  pass "$name release: detected and the previous image restored"
done

(cd "$work" && exec scripts/deploy.sh "$UNREADY") >"$work/interrupted.log" 2>&1 &
pid=$!
for _ in $(seq 1 120); do [ "$(running 2>/dev/null)" = "$UNREADY" ] && break; sleep 1; done
[ "$(running)" = "$UNREADY" ] || fail "interrupt test: the switch never happened"
kill -TERM $pid
got=0
wait $pid || got=$?
output="$(cat "$work/interrupted.log")"
[ "$got" = 1 ] || fail "interrupted deploy exited $got"
said "restored: $NEW is serving again"
[ ! -e "$work/state/lock" ] || fail "interrupted deploy left the lock"
unchanged "interrupted deploy"
pass "interrupted deploy: previous image restored, lock released"

cp "$work/.env" "$work/env.good"
for bad in 's|^SITE_URL=.*|SITE_URL=http://rehearsal.example.test|' 's|^APP_DB_PASSWORD=.*|APP_DB_PASSWORD=wrongpassword|'; do
  sed "$bad" "$work/env.good" >"$work/.env"
  before="$(docker inspect -f '{{.Id}}' $APP)"
  expect 1 --rollback "$PREV"
  said "nothing was switched"
  [ "$(docker inspect -f '{{.Id}}' $APP)" = "$before" ] || fail "a bad .env replaced the running container"
  expect 1 "$NEW"
  said "nothing was switched"
  cp "$work/env.good" "$work/.env"
  unchanged "bad .env"
done
pass "unusable settings or database password: refused before the running container is touched"

mkdir "$work/state/lock"
expect 1 "$NEW"
said "another deployment is running"
rmdir "$work/state/lock"
unchanged "locked"
pass "a second deployment is refused while one holds the lock"

# --- rollback across a schema change --------------------------------------------------------------------------
expect 0 "$NEWER"
[ "$(sql 'SELECT version_num FROM alembic_version')" = 9998 ] || fail "newer release did not migrate"
expect 0 --rollback
[ "$(running)" = "$NEW" ] && [ "$(recorded previous)" = "$NEWER" ] || fail "rollback did not restore the last release"
expect 0 --rollback "$PREV"
[ "$(running)" = "$PREV" ] || fail "rollback to a named release failed"
[ "$(sql 'SELECT version_num FROM alembic_version')" = 9998 ] || fail "rollback touched the schema"
[ "$(status /ready)" = 200 ] || fail "the previous release is not ready on the newer schema"
for path in / /about /projects /projects/pokemon /contact /privacy /sitemap.xml; do
  [ "$(status $path)" = 200 ] || fail "previous release on newer schema: $path"
done
[ "$(content)" = "$edited" ] || fail "rollback changed content"
pass "rollback: older images serve on the newer schema, database untouched"

expect 1 "$NEW"
said "use --rollback"
[ "$(running)" = "$PREV" ] || fail "an older release was switched to without --rollback"
pass "deploying an older release without --rollback fails safely"
expect 0 --rollback "$NEWER"

expect 1 --rollback "$BADPAGE"
said "restored: $NEWER is serving again"
[ "$(recorded current)" = "$NEWER" ] || fail "failed rollback changed the record"
pass "rollback to a broken image: the running release is restored"

echo "$CRASH" >"$work/state/current" # pretend the release to restore is itself broken
expect 2 --rollback "$UNREADY"
said "RESTORE FAILED"
echo "$NEWER" >"$work/state/current"
expect 0 --rollback "$NEWER"
[ "$(status /ready)" = 200 ] || fail "did not recover after a failed restore"
pass "failed restore is reported with exit code 2 and is recoverable"

docker rmi -f "$IMAGE_REPO:$NEWER" >/dev/null 2>&1 || true
expect 1 "$CRASH"
said "no longer available"
[ "$(status /ready)" = 200 ] || fail "refusal disturbed the running release"
pass "refuses to deploy when the running release could not be restored"

# --- persistence and recovery -------------------------------------------------------------------------------
echo "$PREV" >"$work/state/current"
dc down -v >/dev/null 2>&1
docker volume inspect $DB_VOLUME >/dev/null || fail "down -v removed the database volume"
expect 0 --rollback "$NEW"
for _ in $(seq 1 30); do [ "$(status /ready)" = 200 ] && break; sleep 1; done
[ "$(content)" = "$edited" ] || fail "content lost across down -v and up"
pass "containers removed with 'down -v' and recreated: database and edits intact"

dump="$(ls "$work"/backups/*.dump | sort | tail -1)"
[ "$(ls "$work"/backups/*.dump | wc -l)" -le 5 ] || fail "old backups are not pruned"
sql "UPDATE content_slot SET value='Changed after the dump' WHERE key='headline'"
# The steps in ROLLBACK.md, "Restore the database".
dc stop portfolio-app >/dev/null 2>&1
dc exec -T portfolio-db dropdb -U postgres portfolio_db
dc exec -T portfolio-db createdb -U postgres -O portfolio_app portfolio_db
dc exec -T portfolio-db pg_restore -U postgres -d portfolio_db --exit-on-error <"$dump" || fail "backup does not restore"
# The dump may come from a newer release than the running one; ROLLBACK.md says that this error is expected then.
output="$(dc run --rm --no-deps -T portfolio-app alembic upgrade head 2>&1)" || said "Can't locate revision"
dc up -d --wait portfolio-app >/dev/null 2>&1 || fail "app does not start on the restored database"
for _ in $(seq 1 30); do [ "$(status /ready)" = 200 ] && break; sleep 1; done
[ "$(status /ready)" = 200 ] && [ "$(content)" = "$edited" ] || fail "restored database is not served as dumped"
[ "$(sql "SELECT string_agg(DISTINCT tableowner, ',') FROM pg_tables WHERE schemaname='public'")" = portfolio_app ] ||
  fail "restored tables have the wrong owner"
pass "pre-deploy backup restores over the live database by the documented steps"

echo "REHEARSAL PASSED"
