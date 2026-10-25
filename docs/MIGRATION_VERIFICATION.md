# Migration verification

Status: NOT READY — no production database or Sheets backup was provided and no cutover is authorized.

Required before any production cutover:

1. Capture encrypted DB and Sheets backups outside the application filesystem.
2. Record row counts, purchase counts, point totals and checksums.
3. Restore to an isolated staging copy and run the additive migration dry-run.
4. Compare old/new counts, balances, purchase history and role mappings.
5. Exercise rollback and restore drill.
6. Obtain explicit owner approval for cutover; stop competing writers if needed.
7. Monitor reconciliation and keep a rollback window.

This project must not infer backup success from a local SQLite file or from Render configuration alone.
