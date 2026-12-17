#!/bin/sh
# Nightly Postgres backup (D-066), run by the `backup` service in docker-compose.prod.yml.
# Once a day, at BACKUP_HOUR_UTC, writes /backups/pravesh-YYYY-MM-DD.dump (pg_dump custom
# format) and keeps the newest BACKUP_KEEP files.
#
#   docker compose -f docker-compose.prod.yml exec backup pravesh-backup now   # one right now
set -eu

KEEP="${BACKUP_KEEP:-7}"
HOUR="${BACKUP_HOUR_UTC:-21}"   # 21:00 UTC is 02:30 in India

backup_now() {
  file="/backups/pravesh-$(date -u +%Y-%m-%d).dump"
  pg_dump --format=custom --no-owner --file="$file.partial"
  mv "$file.partial" "$file"
  ls -1t /backups/pravesh-*.dump | tail -n +"$((KEEP + 1))" | xargs -r rm -f --
  echo "$(date -u +%FT%TZ) backup written: $file ($(du -h "$file" | cut -f1))"
}

if [ "${1:-}" = "now" ]; then
  backup_now
  exit 0
fi

echo "Backups run daily at ${HOUR}:00 UTC, keeping the newest ${KEEP}."
while true; do
  if [ "$(date -u +%H)" -eq "$HOUR" ] && [ ! -f "/backups/pravesh-$(date -u +%Y-%m-%d).dump" ]; then
    backup_now || echo "$(date -u +%FT%TZ) backup FAILED" >&2
  fi
  sleep 300
done
