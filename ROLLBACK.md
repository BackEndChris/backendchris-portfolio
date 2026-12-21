# Deploying and rolling back

Everything runs on the server in `/srv/portfolio` (prerequisites: [docs/infra-handoff.md](docs/infra-handoff.md)).

**Pictures.** Rollback and `--restore` leave the `portfolio_media` volume alone. A restore onto a new server also needs the media files (`docs/infra-handoff.md`, "Backup and restore").

**As root.** On the production server `/srv/portfolio` is root-owned and Docker needs root: work in a root shell (`sudo -i`) or prefix every command with `sudo -H`, `git` included. A redirect after `sudo` (`sudo cmd > file`) is done by your own account, not root's: use `sudo sh -c 'cmd > file'`.
Rehearsed locally and in CI by `scripts/rehearse_deploy.sh`. Deploy, rollback and restore were also run on the real server during private qualification on 2026-12-15.

## Deploy
```bash
cd /srv/portfolio
git fetch && git checkout <sha>      # deploy files and image from the same commit
scripts/build_image.sh <sha>         # only while images are not published
scripts/deploy.sh <sha>              # full 40-character sha
```
The first deployment ever adds `--init`, which creates the database volume and seeds it. Without `--init` a missing volume stops the script, so a lost volume cannot be replaced by an empty database unnoticed.

A dropped SSH session does not stop the script; `state/history.log` shows how it ended.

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

## Restore the database (loses everything changed since the dump)
```bash
scripts/deploy.sh --restore backups/<file>.dump
```
Works with the pre-deploy dumps and with any `pg_dump -Fc` of `portfolio_db`, including Infra's backups. The running release stays; the live database is never dropped:

1. The dump is loaded into a second database, `portfolio_db_incoming`.
2. If the dump's schema is older than the running release, it is migrated there. If it comes from a newer release it is left as it is, and accepted only if the running release has every column it needs.
3. The app stops, the two databases swap names in one transaction, and the app starts and is verified.

A damaged or unusable dump stops at step 1 or 2 with nothing changed. A failure or interruption at step 3 puts the previous database back. The site is unavailable only during step 3.

The previous database is kept as `portfolio_db_replaced_<time>`. Once the restored data is confirmed, remove it to free the space:
```bash
docker exec portfolio-portfolio-db-1 dropdb -U postgres portfolio_db_replaced_<time>
```
If the script is killed outright during step 3, list the databases (`docker exec portfolio-portfolio-db-1 psql -U postgres -l`), remove `state/lock` and make sure the one called `portfolio_db` is the one you want before starting the app.

If step 3 reports `RESTORE FAILED` naming that database, the old data is still in it: fix the database container first, then rename it back with `ALTER DATABASE ... RENAME TO portfolio_db`.

**On a new server** (disaster recovery): deploy with `--init`, then restore the off-server backup.
