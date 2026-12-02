#!/bin/bash
# IDSEA only. Run as a dedicated privileged backup account.
# Cron example (server timezone): 0 2 * * * /var/www/idsea/deploy/backup.sh
set -Eeuo pipefail
umask 077
BACKUP_DIR=/var/backups/idsea/recovery
DB_NAME=idsea_db
UPLOAD_DIR=/var/www/idsea/backend/uploads
RETENTION_DAYS=30
mkdir -p "$BACKUP_DIR"
chmod 700 "$BACKUP_DIR"
exec 9>"$BACKUP_DIR/.backup.lock"
flock -n 9 || { echo "IDSEA backup already running"; exit 1; }
DATE=$(date -u +%Y%m%dT%H%M%SZ)
WORK=$(mktemp -d "$BACKUP_DIR/.partial.XXXXXXXX")
trap 'rc=$?; if [ "$rc" -ne 0 ]; then echo "IDSEA BACKUP FAILED (exit $rc)" >&2; fi; rm -rf -- "$WORK"; exit "$rc"' EXIT
test -d "$UPLOAD_DIR"
# Supply authentication using a root-only MongoDB tools config if needed.
args=(--db "$DB_NAME" --archive="$WORK/database.archive.gz" --gzip)
if [ -n "${IDSEA_MONGO_BACKUP_CONFIG:-}" ]; then
  args+=(--config "$IDSEA_MONGO_BACKUP_CONFIG")
fi
mongodump "${args[@]}"
tar -C "$UPLOAD_DIR" -czf "$WORK/uploads.tar.gz" .
test -s "$WORK/database.archive.gz"
gzip -t "$WORK/database.archive.gz"
tar -tzf "$WORK/uploads.tar.gz" >/dev/null
printf 'database=%s\ncreated_utc=%s\nsnapshot=live_non_atomic\n' "$DB_NAME" "$DATE" > "$WORK/backup-info.txt"
(cd "$WORK" && sha256sum database.archive.gz uploads.tar.gz backup-info.txt > SHA256SUMS && sha256sum -c SHA256SUMS)
# Optional GPG recipient: configure a trusted backup public key before enabling.
if [ -n "${IDSEA_BACKUP_GPG_RECIPIENT:-}" ]; then
  tar -C "$WORK" -cf - database.archive.gz uploads.tar.gz backup-info.txt SHA256SUMS |
    gpg --batch --yes --trust-model always --recipient "$IDSEA_BACKUP_GPG_RECIPIENT" --encrypt --output "$WORK/recovery.tar.gpg"
  test -s "$WORK/recovery.tar.gpg"
  rm -- "$WORK/database.archive.gz" "$WORK/uploads.tar.gz" "$WORK/backup-info.txt" "$WORK/SHA256SUMS"
fi
mv -- "$WORK" "$BACKUP_DIR/$DATE"
echo "IDSEA backup complete: $BACKUP_DIR/$DATE"
# Prune only completed recovery directories, after successful publication.
find "$BACKUP_DIR" -mindepth 1 -maxdepth 1 -type d -name '20??????T??????Z' -mtime +$RETENTION_DAYS -exec rm -rf -- {} +
