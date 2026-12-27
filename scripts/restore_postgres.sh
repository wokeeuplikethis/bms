#!/usr/bin/env bash
set -euo pipefail

if [[ "${RESTORE_TARGET:-}" != "development" ]]; then
  echo "Refusing restore: set RESTORE_TARGET=development explicitly." >&2
  exit 2
fi
if [[ "${CONFIRM_RESTORE:-}" != "YES" ]]; then
  echo "Refusing restore: set CONFIRM_RESTORE=YES after verifying the target." >&2
  exit 2
fi
: "${DATABASE_URL:?Set DATABASE_URL to the DEVELOPMENT PostgreSQL connection string}"

BACKUP_FILE="${1:?Usage: RESTORE_TARGET=development CONFIRM_RESTORE=YES DATABASE_URL=... $0 backup.dump}"
if [[ ! -f "$BACKUP_FILE" ]]; then
  echo "Backup file not found: $BACKUP_FILE" >&2
  exit 2
fi
if [[ -f "$BACKUP_FILE.sha256" ]]; then
  sha256sum --check "$BACKUP_FILE.sha256"
fi

pg_restore --clean --if-exists --no-owner --no-acl --single-transaction --dbname="$DATABASE_URL" "$BACKUP_FILE"
echo "Development database restore completed."
