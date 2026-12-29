#!/usr/bin/env bash
set -euo pipefail

# Controlled PostgreSQL backup with SHA-256 integrity checksum.
# Usage: ./scripts/backup_postgres.sh [output_dir]

OUT_DIR="${1:-./backups}"
CONTAINER="${POSTGRES_CONTAINER:-accessguard-postgres}"
TIMESTAMP="$(date -u +%Y%m%dT%H%M%SZ)"
BACKUP_FILE="${OUT_DIR}/accessguard_${TIMESTAMP}.sql.gz"
TMP_FILE="${BACKUP_FILE}.tmp"

mkdir -p "${OUT_DIR}"
trap 'rm -f "${TMP_FILE}"' EXIT

docker exec "${CONTAINER}" sh -c 'pg_dump -U "$POSTGRES_USER" "$POSTGRES_DB"' | gzip > "${TMP_FILE}"
mv "${TMP_FILE}" "${BACKUP_FILE}"
sha256sum "${BACKUP_FILE}" > "${BACKUP_FILE}.sha256"

echo "Backup created: ${BACKUP_FILE}"
echo "Checksum saved: ${BACKUP_FILE}.sha256"
