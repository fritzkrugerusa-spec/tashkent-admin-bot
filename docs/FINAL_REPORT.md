# TASHKENT ADMIN MANAGER V2 SECURE — final local status

Date: 2026-10-26. This report records verified local work; it is not a production security certification. The complete 54-section assessment is in `PROMPT_REQUIREMENTS_MATRIX.md`.

## Completed locally

- Server 92 is canonical in API payloads, bot text and Mini App. The legacy Render hostname containing `admin62` is retained to avoid changing the public URL.
- Owner Control Panel contains all ten requested sections, Telegram+TOTP authentication, one-time replay protection, secure session rotation/revocation, CSRF, step-up TOTP for actions, audit, alerts, bot/API/DB/Sheets/wallet/Render status and real read-only Sheets-vs-wallet reconciliation.
- Normal-user REST sessions are short-lived, opaque, revocable and CSRF-protected. Legacy TMA authorization remains compatible. Active staff membership is rechecked against Sheets on every request.
- REST v1 includes real user/admin/role/report/statistics/store/purchase/wallet/notification reads and safe report create/approve/reject, purchase and role-change writes. Writes use strict allowlists, RBAC, ownership checks, rate limits and idempotency keys.
- SQLite is the target financial source of truth: non-negative wallets, immutable transactions, purchase/report events, one decision per report and atomic outbox creation. External Telegram/Sheets work is handled by a bounded retry worker. Role and point synchronization use compare-and-set behavior.
- Process-local bot and HTTP telemetry, Sheets diagnostics and safe Render environment metadata are visible in Owner Panel. Unavailable durable/multi-instance metrics are not fabricated.
- Production and dev lockfiles, CycloneDX SBOM, GitHub quality workflow, custom SAST, Bandit and pip-audit gates were added.
- Python packaging now explicitly includes only `app*`, carries Mini App static assets, excludes SQL migrations from package discovery and supports both locked Render installation and `pip install .`. Render Python is pinned to 3.12.14.
- Local SQLite backup/restore drill verifies integrity and table row counts and refuses overwrite/same-file targets.
- Server 92, sessions, CSRF, replay, IDOR ownership, wallet races, report lifecycle, outbox, reconciliation, backup and Owner flows have regression coverage.

## Verification summary

- Full test count: see `TEST_RESULTS.md` (final gate must be green before archive creation).
- `pip-audit 2.9.0 -r requirements.lock`: no known vulnerabilities.
- Bandit 1.8.6 (`app`, `scripts`, medium/high): no findings after code fixes.
- Custom SAST/secret baseline: pass.
- `pip check`, Python compile and both production JavaScript syntax checks: pass.
- Real browser: Owner desktop and Mini App rendered; all Owner navigation, Settings, Mini App navigation/form and accessibility headings/names were inspected. Two defects found and fixed (metric word splitting and stale screen `h1`). Chrome DevTools console/network/performance tooling was unavailable in this environment.

## Remaining risks and blocked production gates

- No production Render deployment was performed, as explicitly required. No production Sheets write, wallet cutover or data migration was performed.
- Production wallet/Sheets reconciliation, backup, staging restore, rollback rehearsal and owner sign-off are still required. Local fixture drills do not prove production recoverability.
- Current Render `free` plan has no persistent disk; SQLite can be lost on restart/deploy. Production requires a persistent disk or managed transactional database before wallet cutover.
- `ENABLE_NEW_WALLET` and `ENABLE_NEW_GOOGLE_SYNC` intentionally remain false in `render.yaml`. Enabling them requires a zero-conflict production dry-run and separate approval.
- In-memory limits/telemetry are process-local; multiple instances require a shared limiter and durable metrics backend.
- Telegram delivery is at-least-once across the narrow crash window between remote success and local outbox acknowledgement; operators must detect rare duplicate notifications.
- WebAuthn/passkeys, external tamper-evident audit retention, full privacy retention/export/delete workflow, dependency artifact hashes/signatures and complete generated OpenAPI schemas remain absent.
- `app/api/v1.py` and `app/db.py` exceed the preferred review size and should be split before the next major feature. This is maintainability debt, not a hidden security claim.
- Generic profile/admin PATCH, wallet adjustment endpoints and v1 leadership broadcast wrappers remain intentionally unregistered because no authoritative safe business contract was supplied; legacy Mini App leadership routes remain compatible.

## Disposition

The code is a **verified local release candidate**, not production-ready. Production status remains **BLOCKED** until the gates above pass and the owner separately authorizes Render deployment.
