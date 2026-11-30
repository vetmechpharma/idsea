#!/bin/bash
# Restore a verified native backup into an isolated database and private upload directory.
# This script NEVER replaces the production database or uploads.
set -Eeuo pipefail
umask 077
BACKUP=$(realpath -- "${1:?Usage: bash restore-test.sh /path/to/decrypted-backup}")
test -d "$BACKUP"
(cd "$BACKUP" && sha256sum --strict -c SHA256SUMS)
test -f "$BACKUP/database.archive.gz"
test -f "$BACKUP/uploads.tar.gz"
TEST_DB="idsea_restore_test_$(date -u +%Y%m%dT%H%M%SZ)_$RANDOM"
TEST_DIR=$(mktemp -d /var/backups/idsea/restore-test.XXXXXXXX)
args=(--archive="$BACKUP/database.archive.gz" --gzip --nsInclude='idsea_db.*' --nsFrom='idsea_db.*' --nsTo="$TEST_DB.*" --stopOnError)
if [ -n "${IDSEA_MONGO_BACKUP_CONFIG:-}" ]; then
  args+=(--config "$IDSEA_MONGO_BACKUP_CONFIG")
fi
mongorestore "${args[@]}"
# Extract only regular files/directories to a new private directory.
python3 - "$BACKUP/uploads.tar.gz" "$TEST_DIR" <<'PY'
import pathlib, sys, tarfile
dest = pathlib.Path(sys.argv[2]).resolve()
with tarfile.open(sys.argv[1], 'r:gz') as tf:
    members = tf.getmembers()
    for m in members:
        target = (dest / m.name).resolve()
        if not target.is_relative_to(dest) or not (m.isfile() or m.isdir()):
            raise ValueError("Unsafe archive entry")
    for m in members:
        target = (dest / m.name).resolve()
        if m.isdir():
            target.mkdir(parents=True, exist_ok=True)
        else:
            target.parent.mkdir(parents=True, exist_ok=True)
            with tf.extractfile(m) as src, target.open('xb') as out:
                import shutil
                shutil.copyfileobj(src, out)
PY
echo "Isolated database: $TEST_DB"
echo "Isolated uploads: $TEST_DIR"
echo "Production unchanged. Review counts, indexes and application behavior before promoting."
