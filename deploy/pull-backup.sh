#!/usr/bin/env bash
# Off-server backup (D-079, D-080). Run it on your own computer (Windows: inside WSL), not on
# the server. It connects over SSH and streams a fresh database dump and the media volume
# (event covers) into a new dated folder on this computer, checks that both can be read back,
# and keeps the newest 14 folders.
#
#   deploy/pull-backup.sh ubuntu@203.0.113.7
#
# It only reads on the server: the dump and the media archive are streamed straight over SSH,
# so nothing is written, changed or deleted there (the nightly backups in the `backups`
# volume are left alone). Any failed step stops the run with "BACKUP FAILED" and a non-zero
# exit code, deletes the half-written folder and leaves LAST_RUN_FAILED.txt next to the
# backups until a later run succeeds.
#
# Settings (environment variables, all optional):
#   BACKUP_DIR   where the folders go            (default: ~/pravesh-backups; never inside the repo)
#   KEEP         how many folders to keep        (default: 14)
#   REMOTE_DIR   the repo folder on the server   (default: pravesh, in the SSH user's home)
#   SSH_OPTS     extra options for ssh           (for example "-i ~/.ssh/oracle -p 22")
#
# Not saved here on purpose: the server's .env and TICKET_SIGNING_KEY. Keep those in a password
# manager (docs/DEPLOY.md, "Off-server backups").
set -Eeuo pipefail

HOST="${1:-}"
BACKUP_DIR="${BACKUP_DIR:-$HOME/pravesh-backups}"
KEEP="${KEEP:-14}"
REMOTE_DIR="${REMOTE_DIR:-pravesh}"
SSH_BIN="${PULL_BACKUP_SSH:-ssh}"   # tests swap in a stand-in for ssh; leave it unset
read -r -a SSH_EXTRA <<<"${SSH_OPTS:-}"

step="starting"
work=""
dir_ok=""
fail() {
  local reason="$1"
  echo "BACKUP FAILED while ${step}: ${reason}" >&2
  if [[ -n "$work" && -d "$work" ]]; then rm -rf -- "$work"; fi
  if [[ -n "$dir_ok" ]]; then
    printf '%s  %s failed while %s: %s\n' "$(date '+%F %T')" "${HOST:-?}" "$step" "$reason" \
      >"$BACKUP_DIR/LAST_RUN_FAILED.txt"
  fi
  exit 1
}
trap 'fail "command failed (line $LINENO, exit $?)"' ERR
trap 'fail "interrupted"' INT TERM

if [[ -z "$HOST" || "$HOST" == -* ]]; then
  echo "Usage: deploy/pull-backup.sh user@server   (see the comments at the top of this file)" >&2
  exit 2
fi
if ! [[ "$KEEP" =~ ^[1-9][0-9]*$ ]]; then fail "KEEP must be a whole number of 1 or more"; fi

step="checking the backup folder"
BACKUP_DIR="$(realpath -m -- "$BACKUP_DIR")"
repo="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd -P)"
case "$BACKUP_DIR/" in
  "$repo"/*) fail "BACKUP_DIR ($BACKUP_DIR) is inside the repo; choose a folder outside it" ;;
esac
mkdir -p -- "$BACKUP_DIR"
dir_ok=1

# Reading a dump back needs pg_restore 19 or newer (the server runs Postgres 19, and an older
# pg_restore can't read its dumps). A local one is used only if it is new enough; otherwise the
# postgres:19-alpine image through Docker (D-081).
step="finding pg_restore 19 or newer"
local_major=""
if command -v pg_restore >/dev/null 2>&1; then
  local_major="$(pg_restore --version 2>/dev/null | sed -nE 's/.*\) ([0-9]+).*/\1/p' | head -n 1)"
fi
if [[ "$local_major" =~ ^[0-9]+$ ]] && ((local_major >= 19)); then
  pg_list() { pg_restore --list "$1"; }
  checker="pg_restore $local_major (local)"
elif command -v docker >/dev/null 2>&1 && docker info >/dev/null 2>&1; then
  pg_list() { docker run --rm -i postgres:19-alpine pg_restore --list <"$1"; }
  checker="pg_restore from the postgres:19-alpine image (Docker)"
else
  found="no pg_restore"
  if [[ -n "$local_major" ]]; then found="pg_restore $local_major (too old)"; fi
  fail "checking the dump needs pg_restore 19 or newer, and this computer has $found and no
running Docker. Easiest fix: install Docker Desktop, turn on its WSL integration and start it,
then run this again (it uses the postgres:19-alpine image). Or install the PostgreSQL 19 client
from the PostgreSQL apt repository (apt.postgresql.org); Ubuntu's own postgresql-client is older."
fi

# One command on the server, run inside the repo folder there. Read-only by construction.
remote() {
  "$SSH_BIN" -o BatchMode=yes -o ServerAliveInterval=30 "${SSH_EXTRA[@]}" "$HOST" \
    "set -eu; cd -- '$REMOTE_DIR'; C='docker compose -f docker-compose.prod.yml'; $1"
}

stamp="$(date '+%Y%m%d-%H%M%S')"
final="$BACKUP_DIR/pravesh-$stamp"
work="$final.partial"
mkdir -- "$work"

step="connecting to $HOST"
remote '$C ps --status running --services' >"$work/services.txt"
for service in postgres api; do
  grep -qx "$service" "$work/services.txt" || fail "the $service service isn't running on the server"
done
rm -- "$work/services.txt"

step="dumping the database"
remote '$C exec -T postgres sh -c '\''pg_dump --format=custom --no-owner -U "$POSTGRES_USER" -d "$POSTGRES_DB"'\''' \
  >"$work/database.dump"

step="checking the database dump"
pg_list "$work/database.dump" >"$work/database.list"
grep -q "TABLE DATA public events " "$work/database.list" || fail "the dump has no events table"
grep -q "TABLE DATA public alembic_version " "$work/database.list" \
  || fail "the dump has no alembic_version table"

step="downloading the media volume"
remote '$C exec -T api tar -C /data/media -czf - .' >"$work/media.tar.gz"

step="checking the media archive"
tar -tzf "$work/media.tar.gz" >"$work/media.list"

step="finishing"
(cd -- "$work" && sha256sum database.dump media.tar.gz >SHA256SUMS)
mv -- "$work" "$final"
work=""
rm -f -- "$BACKUP_DIR/LAST_RUN_FAILED.txt"

step="removing old copies"
# Only finished folders made by this script count; .partial leftovers and other files are ignored.
mapfile -t old < <(
  find "$BACKUP_DIR" -mindepth 1 -maxdepth 1 -type d -regextype posix-extended \
    -regex '.*/pravesh-[0-9]{8}-[0-9]{6}' -printf '%f\n' | sort -r | tail -n +"$((KEEP + 1))"
)
for name in "${old[@]}"; do rm -rf -- "${BACKUP_DIR:?}/$name"; done

tables=$(grep -c "TABLE DATA public " "$final/database.list")
files=$(grep -vc '/$' "$final/media.list" || true)
echo "Backup saved: $final"
echo "  database.dump  $(du -h "$final/database.dump" | cut -f1), $tables tables"
echo "  media.tar.gz   $(du -h "$final/media.tar.gz" | cut -f1), $files files"
echo "  kept the newest $KEEP copies (${#old[@]} older removed); checked with $checker"
