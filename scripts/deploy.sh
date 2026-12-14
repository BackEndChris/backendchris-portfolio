#!/usr/bin/env bash
# Deploy or roll back the portfolio. Run on the server from the deploy directory; see ROLLBACK.md.
#
#   scripts/deploy.sh <commit-sha>           back up, migrate, switch, verify; restore the old image on failure
#   scripts/deploy.sh <commit-sha> --init    first deployment: also creates the database volume and seeds it
#   scripts/deploy.sh --rollback [sha]       switch to the previous (or given) image; the database is not touched
#   scripts/deploy.sh --restore <dump>       replace the data with a dump; the previous database is kept
#
# Exit codes: 0 done. 1 failed, and what was running before still runs (or nothing did). 2 failed and the
# site may be down: act now. 64 wrong usage.
set -euo pipefail
export MSYS_NO_PATHCONV=1 # Git Bash only: keep container paths as written

DEPLOY_DIR="${DEPLOY_DIR:-$(cd "$(dirname "$0")/.." && pwd)}"
cd "$DEPLOY_DIR"
# These overrides exist for the rehearsal; on the server the defaults apply. Set them in the shell, not
# in .env, so that this script and Compose always agree.
export IMAGE_REPO="${IMAGE_REPO:-ghcr.io/backendchris/backendchris-portfolio}"
export WEB_NETWORK="${WEB_NETWORK:-web}"
export DB_VOLUME="${DB_VOLUME:-portfolio_db}"
export MEDIA_VOLUME="${MEDIA_VOLUME:-portfolio_media}" # uploaded pictures
VERIFY_TIMEOUT="${VERIFY_TIMEOUT:-90}"
KEEP_BACKUPS="${KEEP_BACKUPS:-5}"
MIN_FREE_MB="${MIN_FREE_MB:-500}" # on top of three times the database, see need_space

usage() {
  echo "usage: deploy.sh <40-character commit sha> [--init] | --rollback [sha] | --restore <dump>" >&2
  exit 64
}
log() {
  local line
  line="$(date -u +%FT%TZ) $*"
  echo "$line" >>state/history.log
  echo "$line" 2>/dev/null || true # the terminal may be gone
}
die() { log "ABORTED: $*" >&2; exit 1; }
compose() { docker compose --env-file .env "$@"; }
is_sha() { [[ "$1" =~ ^[0-9a-f]{40}$ ]]; }
recorded() { cat "state/$1" 2>/dev/null || true; }
record() { echo "$2" >"state/$1.tmp" && mv "state/$1.tmp" "state/$1"; }

mode=deploy
init=false
target=""
while [ $# -gt 0 ]; do
  case "$1" in
    --init) init=true ;;
    --rollback) mode=rollback ;;
    --restore) mode=restore ;;
    -*) usage ;;
    *) [ -z "$target" ] || usage; target="$1" ;;
  esac
  shift
done
[ "$mode" = deploy ] || [ "$init" = false ] || usage

for folder in state backups; do # new folders are private; existing ones are left as they are
  [ -d "$folder" ] || { mkdir "$folder" && { chmod 700 "$folder" 2>/dev/null || true; }; } # Windows has no modes
done
current="$(recorded current)"
dump=""
if [ "$mode" = restore ]; then
  dump="$target" # a path, relative to the deploy directory or absolute
  target="$current"
  [ -n "$dump" ] || usage
  [ -n "$target" ] || die "no release is recorded here; deploy one first (--init), then restore"
  [ -f "$dump" ] || die "no such dump: $dump"
fi
if [ "$mode" = rollback ] && [ -z "$target" ]; then
  target="$(recorded previous)"
  [ -n "$target" ] || die "no previous release is recorded; give the commit sha"
fi
[ -n "$target" ] || usage
is_sha "$target" || die "'$target' is not a full commit sha; tags such as 'latest' are never deployed"

mkdir state/lock 2>/dev/null || die "another deployment is running (if it crashed, remove $DEPLOY_DIR/state/lock)"
pending="" # the image to restore if the script ends while a switch is unconfirmed
replaced="" # while restoring a dump: the name the previous database gets
INCOMING=portfolio_db_incoming

# Replace the app container with the given image.
switch_to() {
  # Always a new container: configuration changes apply and the restart count starts at zero.
  IMAGE_TAG="$1" compose up -d --no-deps --force-recreate portfolio-app
}

# The container runs the wanted image, is healthy, is ready, and its key pages answer.
verify() {
  local tag="$1" cid status deadline
  cid="$(IMAGE_TAG="$tag" compose ps -aq portfolio-app)"
  [ -n "$cid" ] || return 1
  [ "$(docker inspect -f '{{.Config.Image}}' "$cid")" = "$IMAGE_REPO:$tag" ] || return 1
  deadline=$((SECONDS + VERIFY_TIMEOUT))
  while [ "$SECONDS" -lt "$deadline" ]; do
    status="$(docker inspect -f '{{.State.Status}} {{.State.Health.Status}} {{.RestartCount}}' "$cid")"
    case "$status" in
      "running healthy "*) probe "$cid" && return 0 ;;
    esac
    [ "${status##* }" -lt 3 ] || { log "the container keeps restarting"; return 1; }
    sleep 2
  done
  log "not verified within ${VERIFY_TIMEOUT}s (last state: $status)"
  return 1
}

probe() {
  docker exec -i "$1" python - <<'PY' 2>state/probe.err
import re
import urllib.request


def get(path):
    # Raises on any status other than success.
    with urllib.request.urlopen("http://127.0.0.1:8000" + path, timeout=5) as response:
        return response.read().decode("utf-8", "replace")


for path in ("/health", "/ready", "/about", "/projects", "/contact", "/sitemap.xml"):
    try:
        get(path)
    except Exception as error:
        raise SystemExit(f"{path}: {error}")
home = get("/")
get(re.search(r'href="(/assets/site\.css\?v=[0-9a-f]+)"', home).group(1))
PY
}

restore() {
  log "restoring $1"
  if switch_to "$1" && verify "$1"; then
    log "restored: $1 is serving again"
    return 0
  fi
  log "RESTORE FAILED: the site may be down. See ROLLBACK.md, 'When the restore fails'." >&2
  return 1
}

db_exec() { IMAGE_TAG="$target" compose exec -T portfolio-db "$@"; }
db_sql() { db_exec psql -U postgres -d postgres -v ON_ERROR_STOP=1 -qtAc "$1"; }

# Room for the work ahead: the dump, a second copy of the database, and rewritten tables, all in the backup
# folder's filesystem and in Docker's own.
need_space() { # need_space <what for>
  local size need dir free docker_root
  size="$(db_sql "SELECT pg_database_size('portfolio_db')/1048576" | tr -d '\r')"
  [[ "$size" =~ ^[0-9]+$ ]] || die "cannot read the database size"
  need=$(((size + 1) * 3 + MIN_FREE_MB))
  docker_root="$(docker info -f '{{.DockerRootDir}}' 2>/dev/null || true)"
  for dir in "$DEPLOY_DIR/backups" "$docker_root"; do
    [ -n "$dir" ] && [ -d "$dir" ] || continue # Docker Desktop's folder is not on this machine
    free="$(df -Pm "$dir" | awk 'NR==2 {print $4}')"
    [[ "$free" =~ ^[0-9]+$ ]] && [ "$free" -ge "$need" ] ||
      die "not enough free disk for $1: ${need} MB needed in $dir, ${free:-unknown} available"
  done
}

# Rename the live database away and another one into its place, as one transaction: there is never a
# moment without a database called portfolio_db. The app must be stopped.
swap_databases() { # <new name for the live database> <database that takes its place>
  db_exec psql -U postgres -d postgres -v ON_ERROR_STOP=1 -q \
    -c "SELECT pg_terminate_backend(pid) FROM pg_stat_activity WHERE datname IN ('portfolio_db', '$2')" \
    -c "BEGIN; ALTER DATABASE portfolio_db RENAME TO $1; ALTER DATABASE $2 RENAME TO portfolio_db; COMMIT" \
    >/dev/null
}

# Put the previous database back if a restored one was swapped in but never verified.
undo_swap() {
  [ -n "$replaced" ] || return 0
  local found
  found="$(db_sql "SELECT count(*) FROM pg_database WHERE datname = '$replaced'" | tr -d '\r')" || return 1
  [ "$found" = 1 ] || return 0
  IMAGE_TAG="$target" compose stop portfolio-app &&
    swap_databases "$INCOMING" "$replaced" &&
    log "put the previous database back"
}

undo() {
  case "$pending" in
    none) compose_stop && log "stopped the unverified first release" ;;
    *)
      undo_swap || {
        log "RESTORE FAILED: the previous data is in the database $replaced. See ROLLBACK.md." >&2
        return 1
      }
      restore "$pending"
      ;;
  esac
}

finish() {
  code=$?
  trap '' INT TERM HUP # let the recovery finish
  if [ -n "$pending" ]; then
    # The terminal may be gone (dropped SSH session), so the recovery writes to a file, shown afterwards.
    undo >state/recovery.log 2>&1 || code=2
    cat state/recovery.log 2>/dev/null || true
    [ "$code" != 0 ] || code=1
  fi
  rmdir state/lock 2>/dev/null || true
  exit "$code"
}
compose_stop() { IMAGE_TAG="$target" compose stop portfolio-app; }
trap finish EXIT
trap 'exit 1' INT TERM
# A dropped SSH session must not kill the script half-way. With a terminal it sends a hang-up; without one,
# the next write fails with a broken pipe, which is ignored (log() keeps writing to the history file).
trap 'exec >/dev/null 2>&1; exit 1' HUP
trap '' PIPE

# --- checks that change nothing ----------------------------------------------------------------------
[ -f .env ] || die ".env is missing (template: deploy/portfolio.env.example)"
case "$(uname -s)" in
  MINGW* | MSYS*) ;; # Windows has no such permissions
  *) [ "$(stat -c %a .env)" = 600 ] || die ".env must have mode 600" ;;
esac
! grep -q "CHANGE-ME" .env || die ".env still contains CHANGE-ME placeholders"
# Anything else is truncated by Compose ("$") or breaks the database URL.
! grep -E '^(POSTGRES|APP_DB)_PASSWORD=' .env | tr -d '\r' | grep -qvE '^[A-Z_]+=[A-Za-z0-9]+$' ||
  die "database passwords in .env may contain only letters and digits"
[ "$init" = false ] || [ -z "$current" ] || die "--init is only for the first deployment; $current is recorded"
problem="$(IMAGE_TAG="$target" compose config -q 2>&1)" || die "configuration: $problem"
docker network inspect "$WEB_NETWORK" >/dev/null 2>&1 ||
  die "network '$WEB_NETWORK' does not exist; Infra's Caddy stack creates it"

new_volume=false
if ! docker volume inspect "$DB_VOLUME" >/dev/null 2>&1; then
  [ "$init" = true ] || die "database volume '$DB_VOLUME' does not exist. Only a first deployment (--init) creates it; otherwise find out where the data went"
  new_volume=true
fi
# Without a recorded release the database may be empty: seeding it must be asked for.
[ "$mode" = rollback ] || [ -n "$current" ] || [ "$init" = true ] ||
  die "no release is recorded here; a first deployment needs --init"

available() {
  docker image inspect "$IMAGE_REPO:$1" >/dev/null 2>&1 || docker pull "$IMAGE_REPO:$1" >/dev/null 2>&1
}
available "$target" || die "image $IMAGE_REPO:$target is neither here nor can it be pulled"
revision="$(docker image inspect -f '{{index .Config.Labels "org.opencontainers.image.revision"}}' "$IMAGE_REPO:$target")"
[ "$revision" = "$target" ] || die "image $target is labelled with a different commit ('$revision')"
if [ -n "$current" ] && [ "$current" != "$target" ]; then
  available "$current" ||
    die "the running release's image $current is no longer available, so a failure could not be undone"
fi

# --- changes ------------------------------------------------------------------------------------------
log "$mode: $target (running: ${current:-nothing})"
[ "$new_volume" = false ] || docker volume create "$DB_VOLUME" >/dev/null
# Unlike the database, a missing media volume is not fatal: a release from before pictures has none.
docker volume inspect "$MEDIA_VOLUME" >/dev/null 2>&1 || {
  docker volume create "$MEDIA_VOLUME" >/dev/null
  log "created the empty media volume '$MEDIA_VOLUME'"
}
IMAGE_TAG="$target" compose up -d --wait --wait-timeout 120 portfolio-db >/dev/null 2>&1 ||
  die "the database did not become healthy"
# The same settings serve the new and the restored release, so a bad .env must stop us before the switch.
IMAGE_TAG="$target" compose run --rm --no-deps -T portfolio-app python -c '
from app.config import get_settings
from app.db import create_db_engine
settings = get_settings()
create_db_engine(settings.database_url.get_secret_value(), settings.db_connect_timeout_seconds).connect()
' >state/preflight.err 2>&1 || {
  tail -n 5 state/preflight.err >&2
  die "the app cannot start with this configuration or cannot log in to the database; nothing was switched"
}

# Load a dump beside the live database, make sure the running release can serve it, then swap them.
restore_dump() {
  need_space "restoring a dump"
  db_sql "DROP DATABASE IF EXISTS $INCOMING" # left by an earlier, unfinished attempt
  db_sql "CREATE DATABASE $INCOMING OWNER portfolio_app"
  db_exec pg_restore -U postgres -d "$INCOMING" --exit-on-error <"$dump" || {
    db_sql "DROP DATABASE $INCOMING"
    die "the dump could not be restored; the live database is untouched"
  }
  IMAGE_TAG="$target" compose run --rm --no-deps -T -e INCOMING="$INCOMING" portfolio-app python - <<'PY' || {
import os

from sqlalchemy.engine import make_url

url = make_url(os.environ["DATABASE_URL"]).set(database=os.environ["INCOMING"])
os.environ["DATABASE_URL"] = url.render_as_string(hide_password=False)

from alembic import command
from alembic.config import Config
from alembic.script import ScriptDirectory
from sqlalchemy import text

from app.db import create_db_engine, database_is_ready

engine = create_db_engine(os.environ["DATABASE_URL"], 5)
with engine.connect() as conn:
    revision = conn.execute(text("SELECT version_num FROM alembic_version")).scalar_one()
config = Config("alembic.ini")
if revision in {script.revision for script in ScriptDirectory.from_config(config).walk_revisions()}:
    command.upgrade(config, "head")
    print(f"dump at revision {revision}: migrated to the schema of this release")
else:
    print(f"dump at revision {revision}, from a newer release: not migrated")
if not database_is_ready(engine):
    raise SystemExit("this release cannot serve the dump")
engine.dispose()
PY
    db_sql "DROP DATABASE $INCOMING"
    die "the running release cannot use this dump; the live database is untouched"
  }

  replaced="portfolio_db_replaced_$(date -u +%Y%m%d%H%M%S)"
  pending="$target"
  IMAGE_TAG="$target" compose stop portfolio-app
  swap_databases "$replaced" "$INCOMING"
  switch_to "$target" && verify "$target" || exit 1
  pending=""
  log "SUCCESS: data restored from $dump; the previous database is kept as $replaced"
}

if [ "$mode" = restore ]; then
  restore_dump
  exit 0
fi

if [ "$mode" = deploy ]; then
  need_space "the backup and the migration"
  backup="backups/$(date -u +%Y%m%dT%H%M%SZ)-before-${target:0:12}.dump"
  (umask 077 && IMAGE_TAG="$target" compose exec -T portfolio-db pg_dump -U postgres -Fc --exclude-table-data=login_attempt portfolio_db >"$backup") ||
    { rm -f -- "$backup"; die "backup failed; nothing was changed"; }
  log "backup written to $backup"
  # Keep the newest few. These protect against a bad migration; the real backups are Infra's job.
  find backups -name '*.dump' | sort -r | tail -n +"$((KEEP_BACKUPS + 1))" | while read -r old; do rm -- "$old"; done

  # All migrations run in one transaction, so a failure leaves the schema as it was.
  IMAGE_TAG="$target" compose run --rm --no-deps -T portfolio-app alembic upgrade head ||
    die "migration failed; the schema is unchanged. (To go back to an older release use --rollback.)"
  if [ "$init" = true ]; then
    IMAGE_TAG="$target" compose run --rm --no-deps -T portfolio-app python -m app.seed apply ||
      die "seeding failed"
  fi
fi

pending="${current:-none}"
[ "$pending" != "$target" ] || pending=none
[ "$pending" != none ] || [ "$current" != "$target" ] || pending="" # redeploying the same release
if switch_to "$target" && verify "$target"; then
  pending=""
  [ "$current" = "$target" ] || { [ -z "$current" ] || record previous "$current"; }
  record current "$target"
  record release.env "IMAGE_TAG=$target"
  log "SUCCESS: $target is serving"
  if [ "$mode" = deploy ]; then
    report="$(IMAGE_TAG="$target" compose exec -T portfolio-app python -m app.release 2>/dev/null | tail -n 1)" || true
    log "release content check (public launch needs it to pass): ${report:-not available}"
  fi
  exit 0
fi

log "FAILED: $target did not pass verification"
cat state/probe.err >&2 2>/dev/null || true
IMAGE_TAG="$target" compose logs --no-color --tail 30 portfolio-app >&2 || true
if [ "$pending" = "" ]; then
  log "this was a redeploy of the running release, so there is nothing else to restore" >&2
  exit 2
fi
exit 1
