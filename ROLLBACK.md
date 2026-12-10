# Deploying and rolling back

Everything runs on the server in `/srv/portfolio` (prerequisites: [docs/infra-handoff.md](docs/infra-handoff.md)).
Rehearsed locally and in CI by `scripts/rehearse_deploy.sh`; **not yet run on the real server**.

## Deploy
```bash
cd /srv/portfolio
git fetch && git checkout <sha>      # deploy files and image from the same commit
scripts/build_image.sh <sha>         # only while images are not published
scripts/deploy.sh <sha>              # full 40-character sha
```
The first deployment ever adds `--init`, which creates the database volume and seeds it. Without `--init` a missing volume stops the script, so a lost volume cannot be replaced by an empty database unnoticed.

What the script does: checks configuration, network, volume and images; dumps the database to `backups/` (newest five kept); runs the new image's migrations in one transaction; replaces the app container; waits until it is healthy and `/ready` and the public pages answer. If that fails, or the script is interrupted, it starts the previous image again. The site is unavailable for a few seconds during each switch.

| Exit code | Meaning |
|---|---|
| 0 | The requested release is serving |
| 1 | Failed or refused; what ran before still runs (on a first deployment: nothing) |
| 2 | Failed and the site may be down; act now |
| 64 | Wrong usage |

## Roll back
```bash
scripts/deploy.sh --rollback          # the previous successful release
scripts/deploy.sh --rollback <sha>    # a specific one
```
Rollback only switches the image, with the same verification. **It never downgrades or restores the database**, so edits made since the newer release are kept. Do not check out an older commit first.

Running `--rollback` twice returns to the release you rolled away from.

`state/current`, `state/previous` and `state/history.log` record what ran. To run other Compose commands:
```bash
docker compose --env-file .env --env-file state/release.env ps
```

## What rollback cannot do
- Undo a data migration. A migration that changes existing rows needs its own recovery plan before it is merged.
- Run an older image after a migration that removed or tightened something it uses. Migrations may only add or widen; a test enforces this for columns, review covers constraints and data.
- Restore `compose.yml`: the checked-out one is used, so changes to it must stay compatible with the previous image.
- Return to an image that is neither on the server nor in the registry.
- Deploying an older commit without `--rollback` stops at the migration step with nothing changed.

## When the restore fails (exit code 2)
1. `docker compose --env-file .env --env-file state/release.env ps` and `logs portfolio-app portfolio-db`.
2. Database down or disk full: fix that first, then `scripts/deploy.sh --rollback "$(cat state/current)"`.
3. A bad `.env` or `web` network: correct it and run the same command.
4. No release works: leave Caddy on the placeholder page and investigate; the data is in the `portfolio_db` volume.

If the script was killed outright (power loss, `kill -9`), remove `state/lock`, check which image runs (`docker inspect -f '{{.Config.Image}}' portfolio-app`) and deploy the one you want.

## A failed first deployment
Fix the cause and run the same `--init` command again. If the database role was never created (for example the init script could not be read), the new volume is unusable: remove it with `docker volume rm portfolio_db`. Only do that when it has never held content.

## Restore the database (last resort: loses everything changed since the dump)
Take a fresh dump first. Then stop the app, replace the database and start again:
```bash
c="docker compose --env-file .env --env-file state/release.env"
$c exec -T portfolio-db pg_dump -U postgres -Fc portfolio_db > backups/before-restore.dump
$c stop portfolio-app
$c exec -T portfolio-db dropdb -U postgres portfolio_db
$c exec -T portfolio-db createdb -U postgres -O portfolio_app portfolio_db
$c exec -T portfolio-db pg_restore -U postgres -d portfolio_db --exit-on-error < backups/<file>.dump
$c run --rm --no-deps portfolio-app alembic upgrade head   # see below
$c up -d --wait portfolio-app
curl_check='import urllib.request as u; print(u.urlopen("http://127.0.0.1:8000/ready").status)'
$c exec -T portfolio-app python -c "$curl_check"
```
The `alembic upgrade head` line brings an older dump up to the running release. If it reports `Can't locate revision`, the dump comes from a newer release: nothing needs migrating, so continue.
