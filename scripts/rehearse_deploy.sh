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
export DB_VOLUME=portfolio-rehearsal-db MEDIA_VOLUME=portfolio-rehearsal-media VERIFY_TIMEOUT=45
APP=$APP_CONTAINER_NAME
DBC=portfolio-rehearsal-portfolio-db-1
CADDY=portfolio-rehearsal-caddy
# The version Infra runs (caddy/compose.yml, decision 0006), pinned by the same digest.
CADDY_IMAGE=caddy:2.11.9-alpine@sha256:003a97808e781aa9f7e75cc2f43d34d461099031faf5e20faefb9f61126836f0

for leftover in "docker volume inspect $DB_VOLUME" "docker volume inspect $MEDIA_VOLUME" "docker network inspect $WEB_NETWORK" "docker inspect $APP"; do
  ! $leftover >/dev/null 2>&1 || { echo "leftovers of an earlier rehearsal exist ($leftover); remove them first" >&2; exit 1; }
done

work="$(mktemp -d)"
cleanup() {
  docker rm -f $CADDY >/dev/null 2>&1 || true
  (cd "$work" && IMAGE_TAG=cleanup docker compose --env-file .env down -v --remove-orphans) >/dev/null 2>&1 || true
  docker volume rm $DB_VOLUME >/dev/null 2>&1 || true
  docker volume rm $MEDIA_VOLUME >/dev/null 2>&1 || true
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
# The volume now exists but was never confirmed: only --init may use it.
expect 1 "$PREV"
said "a first deployment needs --init"
[ "$(docker inspect -f '{{.State.Running}}' $APP)" = false ] || fail "an unseeded database was put into service"
(cd "$work" && IMAGE_TAG="$CRASH" docker compose --env-file .env down) >/dev/null 2>&1
docker volume rm $DB_VOLUME >/dev/null
pass "failed first deployment: app stopped, nothing recorded, --init still required"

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
if [ "$(uname -s)" = Linux ]; then # Windows has no such modes
  [ "$(stat -c %a "$work/state")" = 700 ] && [ "$(stat -c %a "$work/backups")" = 700 ] ||
    fail "state and backups are not private (mode 700)"
  pass "state and backups are created private"
fi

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
cp "$(ls "$work"/backups/*.dump | sort | tail -n 1)" "$work/head-schema.dump" # taken by this deploy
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

# --- German content written after the upgrade (L5): the new columns exist and German is served -----------------
[ "$(status /de)" = 200 ] || fail "/de is not served after the upgrade"
sql "INSERT INTO content_slot (key, value) VALUES ('headline_de', 'Vom Besitzer bearbeitet');
     UPDATE project SET summary_de='Deutsche Zusammenfassung' WHERE slug='pokemon'"
http /de | grep -q "Vom Besitzer bearbeitet" || fail "German content not served"
http / | grep -q "Edited by the owner" || fail "German edit changed the English page"
[ "$(status /de/projects/routewise)" = 404 ] || fail "a project without German text has a German page"
edited="$(content)" # German text is part of the content from here on
pass "upgrade: German text is stored and served beside the English one"

# --- the owner's path: German written after the upgrade, then back to the old release and forward again ----------
expect 0 --rollback "$PREV"
[ "$(running)" = "$PREV" ] || fail "rollback to the previous release failed"
for path in / /about /projects /projects/pokemon /contact; do
  [ "$(status $path)" = 200 ] || fail "the previous release does not serve $path on the L5 schema"
done
http / | grep -q "Edited by the owner" || fail "the previous release lost the English edit"
# Only a release from before L5 does not know /de (the previous release is newer once L5 is on main).
if git cat-file -e "$PREV:migrations/versions/0005_german_content.py" 2>/dev/null; then
  [ "$(status /de)" = 200 ] || fail "the previous release (with German pages) does not serve /de"
else
  [ "$(status /de)" = 404 ] || fail "the previous release should not know /de"
fi
[ "$(content)" = "$edited" ] || fail "rollback changed content"
sql "UPDATE content_slot SET value='Edited by the owner, while rolled back' WHERE key='headline'"
expect 0 "$NEW"
[ "$(running)" = "$NEW" ] || fail "redeploying the L5 release failed"
http /de | grep -q "Vom Besitzer bearbeitet" || fail "German text lost after rollback and redeploy"
http / | grep -q "while rolled back" || fail "English edit made while rolled back was lost"
[ "$(sql "SELECT summary_de FROM project WHERE slug='pokemon'")" = "Deutsche Zusammenfassung" ] ||
  fail "German project text lost after rollback and redeploy"
sql "UPDATE content_slot SET value='Edited by the owner' WHERE key='headline'"
pass "German text written after the upgrade survives a rollback to the previous release and a redeploy"

curl -s -H "X-Forwarded-For: 203.0.113.9" "http://127.0.0.1:18080/about?via=caddy" >/dev/null
docker run --rm --network $WEB_NETWORK "$IMAGE_REPO:$NEW" python -c \
  'import urllib.request as u; u.urlopen(u.Request("http://portfolio-app:8000/about?via=other", headers={"X-Forwarded-For": "203.0.113.9"}))'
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

# A "docker" that writes part of a dump and then fails, put in front of the real one.
mkdir "$work/shim"
printf '#!/usr/bin/env bash\ncase "$*" in *pg_dump*) printf partial; exit 1 ;; esac\nexec "%s" "$@"\n' \
  "$(command -v docker)" >"$work/shim/docker"
chmod +x "$work/shim/docker"
dumps="$(ls "$work/backups")"
got=0
output="$(PATH="$work/shim:$PATH" deploy "$NEW" 2>&1)" || got=$?
[ "$got" = 1 ] || fail "a failed backup exited $got"
said "backup failed"
[ "$(ls "$work/backups")" = "$dumps" ] || fail "a partial dump was kept"
unchanged "failed backup"
pass "failed backup: nothing changed and no partial dump left"

# A "df" that reports a full disk, put in front of the real one.
mkdir "$work/shimdf"
printf '#!/usr/bin/env bash\necho "Filesystem 1048576-blocks Used Available Capacity Mounted on"\necho "shim 1000 999 1 99%% /"\n' \
  >"$work/shimdf/df"
chmod +x "$work/shimdf/df"
for args in "$NEW" "--restore $work/head-schema.dump"; do
  got=0
  output="$(PATH="$work/shimdf:$PATH" deploy $args 2>&1)" || got=$?
  [ "$got" = 1 ] || fail "low disk: deploy.sh $args exited $got"
  said "not enough free disk"
  [ "$(ls "$work/backups")" = "$dumps" ] || fail "low disk: a dump was written"
  unchanged "low disk"
done
pass "too little free disk: deploy and restore refused before anything changed"

# The SSH session drops after the switch: whatever read the output is gone.
dropped() { # dropped <signal sent as well, or none>
  local reader pid got=0 lines
  lines="$(wc -l <"$work/state/history.log")"
  exec 7> >(exec cat >/dev/null)
  reader=$!
  (cd "$work" && exec scripts/deploy.sh "$UNREADY") >&7 2>&7 7>&- &
  pid=$!
  exec 7>&-
  for _ in $(seq 1 120); do [ "$(running 2>/dev/null)" = "$UNREADY" ] && break; sleep 1; done
  [ "$(running)" = "$UNREADY" ] || fail "dropped session: the switch never happened"
  kill "$reader"
  [ "$1" = none ] || kill -"$1" $pid
  wait $pid || got=$?
  output="$(tail -n +"$((lines + 1))" "$work/state/history.log")"
  [ "$got" = 1 ] || fail "dropped session ($1) exited $got"
  said "restored: $NEW is serving again"
  [ ! -e "$work/state/lock" ] || fail "dropped session left the lock"
  unchanged "dropped session ($1)"
}
dropped HUP
dropped none
pass "dropped session, with and without a hang-up signal: the deploy ran on and restored the previous image"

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
for path in / /about /projects /projects/pokemon /contact /sitemap.xml; do
  [ "$(status $path)" = 200 ] || fail "previous release on newer schema: $path"
done
[ "$(content)" = "$edited" ] || fail "rollback changed content"
[ "$(sql "SELECT value FROM content_slot WHERE key='headline_de'")" = "Vom Besitzer bearbeitet" ] ||
  fail "rollback lost the German text"
[ "$(sql "SELECT summary_de FROM project WHERE slug='pokemon'")" = "Deutsche Zusammenfassung" ] ||
  fail "rollback lost the German project text"
pass "rollback: older images serve on the newer schema, database untouched, German text kept"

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

# A picture as the admin panel stores it, from a 20-megapixel upload inside the app's memory limit.
picture="$(docker exec -i $APP python - <<'PY' | tr -d '\r'
import io
from PIL import Image
from sqlalchemy.orm import Session
from app import models
from app.config import get_settings
from app.db import create_db_engine
from app.services import media

settings, spec, upload = get_settings(), media.IMAGES["photo"], io.BytesIO()
Image.new("RGBA", (5000, 4000), (10, 20, 30, 128)).save(upload, "PNG")
url = media.store(settings.media_dir, spec, media.process(upload.getvalue(), spec))
with Session(create_db_engine(settings.database_url.get_secret_value(), 5)) as db, db.begin():
    db.merge(models.ContentSlot(key="photo", value=url))
print(url)
PY
)" || fail "a large picture could not be processed within the memory limit"
[ "$(docker inspect -f '{{.State.OOMKilled}} {{.RestartCount}}' $APP)" = "false 0" ] || fail "processing a picture restarted the app"
[ "$(status "$picture")" = 200 ] && http / | grep -q "src=\"$picture\"" || fail "the uploaded picture is not served"
dc down >/dev/null 2>&1
expect 0 --rollback "$PREV"
expect 0 --rollback "$NEW" # the database holds the newer rehearsal schema
for _ in $(seq 1 30); do [ "$(status /ready)" = 200 ] && break; sleep 1; done
[ "$(status "$picture")" = 200 ] || fail "the picture did not survive other releases and new containers"
# The media backup and restore documented in docs/infra-handoff.md, through containers for Docker Desktop.
media_run() { MSYS_NO_PATHCONV=1 docker run --rm -i --user root -v $MEDIA_VOLUME:/m "$IMAGE_REPO:$NEW" sh -c "$1"; }
media_run 'tar -C /m -cf - .' >"$work/media.tar"
media_run 'rm -f /m/*.jpg'
[ "$(status "$picture")" = 404 ] && ! http / | grep -q "$picture" || fail "a missing picture is still referenced"
media_run 'tar -C /m -xpf - && chown -R 10001:10001 /m' <"$work/media.tar"
[ "$(status "$picture")" = 200 ] || fail "the restored picture is not served"
sql "DELETE FROM content_slot WHERE key='photo'" >/dev/null
pass "pictures: processed within the limit, kept across releases, backed up and restored"

[ "$(ls "$work"/backups/*.dump | wc -l)" -le 5 ] || fail "old backups are not pruned"
pass "old pre-deploy backups are pruned"

# --- restoring dumps ------------------------------------------------------------------------------------------
kept() { sql "SELECT count(*) FROM pg_database WHERE datname LIKE 'portfolio_db_replaced_%'"; }
headline() { sql "UPDATE content_slot SET value='$1' WHERE key='headline'"; }
dump_of() { docker exec $DBC pg_dump -U postgres -Fc "$1"; }
untouched() { # the same container, the same data, no half-restored database
  [ "$(docker inspect -f '{{.Id}}' $APP)" = "$container" ] || fail "$1: the app was replaced"
  [ "$(content)" = "$edited" ] && [ "$(kept)" = 0 ] || fail "$1: the live database changed"
  [ "$(sql "SELECT count(*) FROM pg_database WHERE datname='portfolio_db_incoming'")" = 0 ] ||
    fail "$1: a half-restored database was left"
  [ "$(status /ready)" = 200 ] || fail "$1: site not serving"
}
container="$(docker inspect -f '{{.Id}}' $APP)"

head -c 3000 "$work/head-schema.dump" >"$work/truncated.dump"
expect 1 --restore "$work/truncated.dump"
said "live database is untouched"
untouched "truncated dump"

docker exec $DBC createdb -U postgres -O portfolio_app scratch
docker exec -i $DBC pg_restore -U postgres -d scratch --exit-on-error <"$work/head-schema.dump"
docker exec $DBC psql -U postgres -d scratch -qc "ALTER TABLE project RENAME COLUMN image TO image_gone"
dump_of scratch >"$work/unusable.dump"
docker exec $DBC dropdb -U postgres scratch
expect 1 --restore "$work/unusable.dump"
said "cannot serve the dump"
untouched "unusable dump"
pass "a damaged or unusable dump is refused with the live database untouched"

# A newer schema than the running release knows: restored without migrating.
dump_of portfolio_db >"$work/newer-schema.dump"
headline "Changed after the dump"
expect 0 --restore "$work/newer-schema.dump"
said "from a newer release: not migrated"
[ "$(content)" = "$edited" ] && [ "$(status /ready)" = 200 ] && [ "$(status /)" = 200 ] || fail "newer dump not served"
[ "$(sql 'SELECT version_num FROM alembic_version')" = 9998 ] || fail "newer dump was migrated"
[ "$(kept)" = 1 ] || fail "the previous database was not kept"
pass "dump from a newer schema: served by the older release, previous database kept"

# An older schema than the running release: migrated before it is swapped in.
NEWER="$(derive newer "$(migration 9998 '    op.execute("ALTER TABLE project ADD COLUMN added_later text")\n    op.execute("CREATE TABLE added_later (id int)")\n')")"
expect 0 "$NEWER"
headline "Changed after the dump"
expect 0 --restore "$work/head-schema.dump"
said "migrated to the schema of this release"
[ "$(sql 'SELECT version_num FROM alembic_version')" = 9998 ] || fail "older dump was not migrated"
[ "$(sql "SELECT count(*) FROM information_schema.columns WHERE table_name='project' AND column_name='added_later'")" = 1 ] ||
  fail "migrated column missing"
[ "$(content)" = "$edited" ] && [ "$(status /ready)" = 200 ] || fail "older dump not served"
[ "$(sql "SELECT string_agg(DISTINCT tableowner, ',') FROM pg_tables WHERE schemaname='public'")" = portfolio_app ] ||
  fail "restored tables have the wrong owner"
expect 0 "$NEWER" # the app role can still log in and migrate the restored database
[ "$(kept)" = 2 ] || fail "previous databases were not kept"
pass "dump from an older schema: migrated, swapped in, deployable afterwards"

headline "Newest edit"
(cd "$work" && exec scripts/deploy.sh --restore "$work/head-schema.dump") >"$work/interrupted.log" 2>&1 &
pid=$!
for _ in $(seq 1 120); do [ "$(kept 2>/dev/null)" = 3 ] && break; sleep 1; done
[ "$(kept)" = 3 ] || fail "interrupted restore: the databases were never swapped"
kill -TERM $pid
got=0
wait $pid || got=$?
output="$(cat "$work/interrupted.log")"
[ "$got" = 1 ] || fail "interrupted restore exited $got"
said "put the previous database back"
[ "$(sql "SELECT value FROM content_slot WHERE key='headline'")" = "Newest edit" ] || fail "interrupted restore lost the newest edit"
[ "$(kept)" = 2 ] && [ "$(status /ready)" = 200 ] || fail "interrupted restore left the site wrong"
pass "interrupted restore: the previous database and app are back"

# --- reset after private qualification --------------------------------------------------------------------
# The commands under "Reset after private qualification" in docs/infra-handoff.md.
(cd "$work" && docker compose --env-file .env --env-file state/release.env down) >/dev/null 2>&1 || fail "reset: down failed"
docker volume rm $DB_VOLUME $MEDIA_VOLUME >/dev/null || fail "reset: the volumes could not be removed"
(cd "$work" && rm -f backups/*.dump state/current state/previous state/release.env)
[ "$(ls "$work/backups" | wc -l)" = 0 ] || fail "reset: dumps are left"
expect 0 "$NEW" --init
[ "$(running)" = "$NEW" ] && [ "$(status /ready)" = 200 ] || fail "reset: the new first deployment is not serving"
[ "$(sql "SELECT count(*) FROM content_slot WHERE value='Newest edit'")" = 0 ] || fail "reset: old data survived"
[ "$(sql "SELECT count(*) FROM pg_database WHERE datname LIKE 'portfolio_db_replaced_%'")" = 0 ] || fail "reset: a kept database survived"
pass "reset after private qualification: the documented commands leave no data behind and --init works again"

echo "REHEARSAL PASSED"
