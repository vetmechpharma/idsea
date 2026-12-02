# IDSEA backup and recovery

## Backup
Admin > Backup & Restore is restricted to super administrators. Browser ZIP downloads contain sensitive data in plaintext. The database ZIP covers all existing application collections and includes counts and SHA-256 hashes, but does not preserve database indexes or collection options and is not a point-in-time snapshot. Use the native VPS backup for disaster recovery.

Run `sudo bash /var/www/idsea/deploy/backup.sh`. Output: /var/backups/idsea/recovery/<UTC timestamp>. Database and uploads are backed up together, checksummed, and retained for 30 days. Live backup is not atomic across collections and files; for a consistent recovery point arrange downtime and stop IDSEA writers before backup. Keep an encrypted offsite copy; optional GPG recipient configuration encrypts the recovery bundle. Configure IDSEA_MONGO_BACKUP_CONFIG with a private MongoDB tools config if authentication is needed. Configure IDSEA_BACKUP_GPG_RECIPIENT only after checking the trusted recipient key and testing decryption. Schedule with root crontab (server timezone): 0 2 * * * /bin/bash /var/www/idsea/deploy/backup.sh >> /var/log/idsea-backup.log 2>&1. Monitor failures externally; cron is not installed by this change.

## Validation and restore
Browser restore endpoints now ONLY validate archives. They never overwrite production. Legacy ZIPs may omit data and have no checksum manifest. Checksums detect corruption, not maliciously modified archives. Browser JSON ZIP validation is bounded; native backup is preferred for large databases.

For native recovery, decrypt into a private directory if needed, then execute `sudo bash /var/www/idsea/deploy/restore-test.sh /path/to/backup`. This restores into a new isolated database and private uploads directory. Inspect collection counts, indexes, configuration and application behavior on an isolated staging instance with external messaging and payments disabled. Do not connect the live application to this test database during validation.

For production recovery: schedule downtime, block public traffic and stop only IDSEA backend/writers, create and verify a fresh pre-restore native backup, validate the intended archive in isolation, then have the authorized VPS operator promote the validated database and uploads with a documented rollback plan. Prefer switching DB_NAME and uploads only after confirming the application configuration and filesystem permissions. Keep the original database and uploads intact until verification; restart IDSEA only, check API health, test membership and payments, then reopen traffic. Do not use --drop on the live database as a routine restore method. Production promotion is intentionally not automated.

Browser JSON archives are logical document exports, not mongorestore archives. To recover JSON, validate the archive first, import each collection JSON array with mongoimport --jsonArray --mode insert into a fresh isolated database, and reconstruct and verify indexes/options before any promotion. Do not import into idsea_db directly. Use trusted backups only and keep credentials and identity files private.

Factory reset is restricted to super administrators and disabled by default; do not enable it on production. No database migration or changes to existing records are required for this update.
