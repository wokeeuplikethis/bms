#!/usr/bin/env bash
set -euo pipefail

: "${DATABASE_URL:?Set DATABASE_URL to the PostgreSQL connection string}"
BACKUP_DIR="${BACKUP_DIR:-./backups}"
umask 077
mkdir -p "$BACKUP_DIR"

STAMP="$(date -u +%Y%m%dT%H%M%SZ)"
OUTPUT="$BACKUP_DIR/bms-$STAMP.dump"

pg_dump --format=custom --no-owner --no-acl --file="$OUTPUT" "$DATABASE_URL"
pg_restore --list "$OUTPUT" >/dev/null
sha256sum "$OUTPUT" > "$OUTPUT.sha256"

printf 'Backup created: %s\n' "$OUTPUT"
printf 'SHA256: '
cut -d ' ' -f 1 "$OUTPUT.sha256"
