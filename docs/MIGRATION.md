# Migration runbook

Apply `migrations/001_additive_financial_security.sql` only to an isolated restored copy first. Compare existing row counts, purchase history and Sheets point totals; verify rollback by restoring the backup. This migration does not migrate balances and does not switch the source of truth.
