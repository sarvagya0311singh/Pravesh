#!/usr/bin/env bash
# Neon backup (Milestone 14, D-084, D-085). Run it on your own computer, in WSL, with Docker
# Desktop running. It makes a pg_dump of the Neon database with the postgres:19-alpine image
# (Neon runs Postgres 19, and only pg_dump 19 or newer can read it), checks that the dump can be
# read back, stores it outside the repo and keeps the newest 14.
#
#   deploy/neon-backup.sh
#
# Covers are stored in the database (STORAGE_BACKEND=database), so this one file is the whole
# backup. Not in it on purpose: the Render settings, and above all TICKET_SIGNING_KEY. Keep
# those in a password manager (docs/DEPLOY.md, "Backups").
#
# The connection string: Neon's DIRECT address (Connection pooling turned off), as copied from
# the Neon console. The script reads it from, in this order:
#   1. the NEON_DATABASE_URL environment variable;
#   2. the file ~/.config/pravesh/neon-url (one line; make it private: chmod 600);
#   3. a hidden prompt.
# It is never printed, never put on a command line (where other programs could see it) and never
# written anywhere but a private temporary file that is deleted when the script ends.
#
# Settings (environment variables, all optional):
#   BACKUP_DIR      where the dumps go          (default: ~/pravesh-backups/neon; never inside the repo)
#   KEEP            how many dumps to keep      (default: 14)
#   DOCKER_NETWORK  a Docker network for pg_dump (only for testing against a local database)
#
# Any failed step stops with "BACKUP FAILED" and a non-zero exit code, deletes the half-written
# file and leaves LAST_RUN_FAILED.txt next to the dumps until a later run succeeds.
set -Eeuo pipefail

BACKUP_DIR="${BACKUP_DIR:-$HOME/pravesh-backups/neon}"
KEEP="${KEEP:-14}"
URL_FILE="$HOME/.config/pravesh/neon-url"
IMAGE="postgres:19-alpine"

step="starting"
work=""
secrets=""
dir_ok=""
cleanup() {
  if [[ -n "$secrets" && -d "$secrets" ]]; then rm -rf -- "$secrets"; fi
}
fail() {
  local reason="$1"
  echo "BACKUP FAILED while ${step}: ${reason}" >&2
  if [[ -n "$work" && -e "$work" ]]; then rm -f -- "$work" "$work.list"; fi
  if [[ -n "$dir_ok" ]]; then
    printf '%s  failed while %s: %s\n' "$(date '+%F %T')" "$step" "$reason" \
      >"$BACKUP_DIR/LAST_RUN_FAILED.txt"
  fi
  cleanup
  exit 1
}
trap 'fail "command failed (line $LINENO, exit $?)"' ERR
trap 'fail "interrupted"' INT TERM
trap cleanup EXIT

if ! [[ "$KEEP" =~ ^[1-9][0-9]*$ ]]; then fail "KEEP must be a whole number of 1 or more"; fi

step="checking the backup folder"
BACKUP_DIR="$(realpath -m -- "$BACKUP_DIR")"
repo="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd -P)"
case "$BACKUP_DIR/" in
  "$repo"/*) fail "BACKUP_DIR ($BACKUP_DIR) is inside the repo; choose a folder outside it" ;;
esac
mkdir -p -- "$BACKUP_DIR"
dir_ok=1

step="checking Docker"
if ! command -v docker >/dev/null 2>&1 || ! docker info >/dev/null 2>&1; then
  fail "Docker isn't running. Start Docker Desktop (with WSL integration on), then run this again."
fi
network_args=()
if [[ -n "${DOCKER_NETWORK:-}" ]]; then network_args=(--network "$DOCKER_NETWORK"); fi

step="reading the connection string"
url="${NEON_DATABASE_URL:-}"
if [[ -z "$url" && -r "$URL_FILE" ]]; then url="$(head -n 1 -- "$URL_FILE")"; fi
if [[ -z "$url" ]]; then
  if [[ ! -t 0 ]]; then
    fail "no connection string: set NEON_DATABASE_URL or put it in $URL_FILE (see the top of this file)"
  fi
  read -rsp "Neon connection string (direct, not pooled; hidden): " url
  echo
fi

# libpq settings in a private file for `docker run --env-file`: the password never appears on
# a command line. sslmode=require from Neon becomes verify-full against the system's trusted
# certificates, so the dump only ever goes to the real Neon server.
umask 077
secrets="$(mktemp -d)"
parse_status=0
NEON_URL="$url" python3 - "$secrets/libpq.env" <<'PY' || parse_status=$?
import os, sys
from urllib.parse import parse_qs, unquote, urlsplit

raw = os.environ["NEON_URL"].strip()
parts = urlsplit(raw)
if parts.scheme not in ("postgres", "postgresql", "postgresql+asyncpg") or not parts.hostname:
    sys.exit(1)
if "-pooler." in parts.hostname:
    sys.exit(3)
query = {k: v[-1] for k, v in parse_qs(parts.query).items()}
sslmode = query.get("sslmode", "")
env = {
    "PGHOST": parts.hostname,
    "PGPORT": str(parts.port or 5432),
    "PGUSER": unquote(parts.username or ""),
    "PGPASSWORD": unquote(parts.password or ""),
    "PGDATABASE": unquote(parts.path.lstrip("/")) or "neondb",
}
if sslmode and sslmode != "disable":
    env["PGSSLMODE"] = "verify-full"
    env["PGSSLROOTCERT"] = "system"
else:
    env["PGSSLMODE"] = "disable"
if query.get("channel_binding"):
    env["PGCHANNELBINDING"] = query["channel_binding"]
with open(sys.argv[1], "w") as f:
    for key, value in env.items():
        if "\n" in value:
            sys.exit(1)
        f.write(f"{key}={value}\n")
PY
case "$parse_status" in
  0) ;;
  3) fail "this is Neon's pooled address. In the Neon console turn off 'Connection pooling' and copy the direct address (pg_dump needs it)" ;;
  *) fail "that isn't a usable postgresql:// connection string" ;;
esac
unset url NEON_DATABASE_URL

stamp="$(date '+%Y%m%d-%H%M%S')"
final="$BACKUP_DIR/pravesh-neon-$stamp.dump"
work="$final.partial"

step="dumping the database (a sleeping Neon database wakes up first)"
docker run --rm -i "${network_args[@]}" --env-file "$secrets/libpq.env" "$IMAGE" \
  pg_dump --format=custom --no-owner --no-privileges >"$work" \
  || fail "pg_dump couldn't read the database (check the connection string, and that the Neon project isn't over its free limits)"

step="checking the dump"
docker run --rm -i "$IMAGE" pg_restore --list <"$work" >"$work.list" \
  || fail "the dump can't be read back"
for table in events alembic_version media_files; do
  grep -q "TABLE DATA public $table " "$work.list" || fail "the dump has no $table table"
done

step="finishing"
tables=$(grep -c "TABLE DATA public " "$work.list")
rm -f -- "$work.list"
mv -- "$work" "$final"
work=""
(cd -- "$BACKUP_DIR" && sha256sum -- "$(basename -- "$final")" >"$(basename -- "$final").sha256")
rm -f -- "$BACKUP_DIR/LAST_RUN_FAILED.txt"

step="removing old copies"
# Only finished dumps made by this script count.
mapfile -t old < <(
  find "$BACKUP_DIR" -mindepth 1 -maxdepth 1 -type f -regextype posix-extended \
    -regex '.*/pravesh-neon-[0-9]{8}-[0-9]{6}\.dump' -printf '%f\n' | sort -r | tail -n +"$((KEEP + 1))"
)
for name in "${old[@]}"; do rm -f -- "${BACKUP_DIR:?}/$name" "${BACKUP_DIR:?}/$name.sha256"; done

echo "Backup saved: $final"
echo "  $(du -h "$final" | cut -f1), $tables tables, checked with pg_restore 19"
echo "  kept the newest $KEEP dumps (${#old[@]} older removed)"
