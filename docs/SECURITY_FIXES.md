# Security fixes and limits

## Verified in local tests

- Replaced fuzzy chief-role matching with exact normalized role strings plus one explicit legacy typo alias.
- Added additive purchase events and `requires_reconciliation` state; failed purchase rows are retained.
- Added v1 request IDs, no-store/security headers and a generic error envelope, including unmatched v1 paths.
- Added server-configured owner Telegram ID allowlist; owner identity is not accepted from client JSON.
- Added CSP and a no-inline-script Owner shell.
- Owner cookie sessions rotate and revoke; CSRF is required on cookie-auth refresh/logout.
- Owner login requires Telegram signature plus per-owner TOTP MFA; signed payload and TOTP step are single-use and claimed atomically.
- Owner initData replay is rejected through a persistent atomic digest claim.
- Owner CSS/JS are served from the Mini App static root through an exact asset allowlist; traversal/unlisted paths are denied.
- V1 reports and purchases are scoped to the caller unless permission grants broader reads; wallet transaction details are caller-scoped.
- Unread notification count is not capped by list pagination; mark-all-read affects only the authenticated Telegram user.
- Owner dashboard reports measured local DB/API samples and labels unavailable sources `DATA_UNAVAILABLE`.
- Normal REST sessions are hashed, rotating, revocable, replay-resistant and CSRF-protected; active membership is rechecked per request.
- REST report/purchase/role writes use strict field allowlists, RBAC, idempotency, cooldowns, atomic wallet transactions and durable outbox events.
- pip-audit reports no known vulnerabilities; Bandit reports no medium/high findings; lockfiles, SBOM and CI gates are committed.
- Local backup/restore and real-browser accessibility checks pass.

## Not implemented or not verified

WebAuthn/passkeys; tamper-evident/external audit retention and complete business-event coverage; shared Redis rate limiting; production wallet/legacy-handler cutover from Sheets; production backup/restore; durable Render/metrics backend; artifact hash/signature pinning; Chrome DevTools console/network/performance verification.
