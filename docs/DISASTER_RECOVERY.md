# Disaster Recovery & Backup Guide (Phase 14)

- **PostgreSQL Backup Script:** `./scripts/backup_postgres.sh [output_dir]` runs `pg_dump | gzip` inside `accessguard-postgres` and emits a `.sha256` checksum file.
- **Verification:** Always verify checksums (`sha256sum -c`) and test restoration into a disposable database before relying on backups.
- **Scope Note:** Automated scheduled backups, encrypted off-site replication, and live restoration timing drills are deployment-time tasks (not executed against real user data in this phase).
