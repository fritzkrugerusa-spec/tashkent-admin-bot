# Release checklist

- [x] Local full regression passes: 107 tests.
- [x] Python/JavaScript syntax, `pip check`, custom SAST, Bandit and pip-audit pass.
- [x] Production lockfile, dev lockfile, CycloneDX SBOM and CI quality workflow exist.
- [x] REST/Owner unauthorized access, replay, CSRF, ownership, idempotency and concurrency tests pass.
- [x] Local backup/restore fixture drill passes integrity and row-count checks.
- [x] Browser rendering and accessibility tree inspected; discovered defects fixed.
- [x] Archive exclusion scan covers secrets, credentials, DBs, caches, tools and nested archives.
- [ ] Production Sheets-vs-wallet reconciliation is conflict-free and owner-approved.
- [ ] Verified production backup restored successfully in staging; RPO/RTO and rollback approved.
- [ ] Persistent Render disk or managed transactional DB configured (free ephemeral SQLite is not acceptable for wallet cutover).
- [ ] Live Telegram, Sheets and Render smoke tests completed against staging.
- [ ] Chrome DevTools console/network/performance trace completed.
- [ ] Explicit production deployment permission obtained.

Disposition: **BLOCKED for production; verified local candidate only.**
