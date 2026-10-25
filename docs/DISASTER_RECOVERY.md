# Disaster recovery

Recovery order: stop writes if required, preserve logs, restore the latest verified database backup to staging, validate counts/checksums and wallet reconciliation, replay only idempotent outbox events, obtain owner approval, then cut over. Never restore an old production backup automatically and never infer a missing balance as zero.

Local isolated status: `scripts/backup_restore.py` was exercised by `tests/test_backup_restore.py`; SQLite integrity and per-table row counts matched after restore, and overwrite/same-file protections passed. This proves the procedure on fixtures only. Production status remains blocked because no production backup, persistent Render disk, credentials, RPO/RTO approval or staging restore target was supplied.
