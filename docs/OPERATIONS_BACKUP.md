# BMS database backup and restore

## Scope and safety

These scripts are manual operational tools. They do not run during application startup or deployment.
The restore script refuses to run unless both `RESTORE_TARGET=development` and
`CONFIRM_RESTORE=YES` are explicitly set. Do not remove that guard for routine work.

Never point a restore at the production branch. For recovery drills, restore into a disposable
Neon development branch or a separate development database first and verify the application
against it before considering any production recovery.

## Create a backup

Requirements: PostgreSQL client tools (`pg_dump`, `pg_restore`, `sha256sum`).

Set `DATABASE_URL` to the development branch connection string in your shell. Do not put it in
the repository, a command-line argument, or a chat message.

~~~bash
export DATABASE_URL='[development connection string]'
BACKUP_DIR=./backups bash scripts/backup_postgres.sh
~~~

The script:
- creates a custom-format PostgreSQL dump;
- sets restrictive local file permissions;
- validates that the dump can be listed by `pg_restore`;
- writes a SHA-256 sidecar file.

Store backups outside the application repository in encrypted storage. Keep more than one
restore point and periodically test restore integrity.

## Restore a development database

Use a fresh disposable development branch when possible. Confirm that `DATABASE_URL` points to
that branch, then run:

~~~bash
export DATABASE_URL='[disposable development connection string]'
RESTORE_TARGET=development CONFIRM_RESTORE=YES bash scripts/restore_postgres.sh ./backups/bms-YYYYMMDDTHHMMSSZ.dump
~~~

Restore uses `--clean --if-exists` inside a single transaction and replaces objects in the target
database. It is intentionally blocked unless the development target and confirmation variables
are present.

## Recovery checklist

1. Identify the exact failed deployment and the last known good backup.
2. Create a new disposable Neon development branch from the current development branch.
3. Restore the backup to the disposable branch.
4. Verify Alembic revision, owner login, business profile, legislation, procurement profile,
   search and exports.
5. Record the restore point and observed data loss window.
6. Only plan production recovery after separate explicit approval and a tested recovery plan.

Neon branch history/restore points remain the preferred first recovery mechanism where available.
These scripts provide an additional portable PostgreSQL dump, not a replacement for provider backups.
