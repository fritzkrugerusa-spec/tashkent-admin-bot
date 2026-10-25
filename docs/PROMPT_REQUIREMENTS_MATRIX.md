# Master prompt coverage (sections 1–54)

Source: the complete attached prompt and the installed skill reference were read in full (363 lines; 54 numbered sections plus API registry and final execution contract). This matrix distinguishes implementation from verification; no row implies production readiness.

| Section | Requirement | Status | Evidence / remaining work |
|---:|---|---|---|
| 1 | Initial factual audit | PARTIAL | Source inventory and findings are documented; line-level review of every source file is not complete. |
| 2 | Architecture refactor | PARTIAL | Additive `app/core`, `app/api`, services and miniapp pieces exist; requested repositories/database/integrations/workers package split is incomplete. |
| 3 | REST API v1 | PARTIAL | Real reads plus normal sessions and safe report create/approve/reject, purchase and role writes are implemented. Generic profile/admin PATCH, wallet adjustment, leadership v1 wrappers and complete field-level OpenAPI schemas remain intentionally absent. |
| 4 | Telegram authentication | VERIFIED LOCALLY | Normal and Owner exchanges use short opaque sessions, rotation, revocation, CSRF and atomic one-time signature claims; every normal request rechecks staff membership. Legacy TMA remains compatible. |
| 5 | RBAC | PARTIAL | Exact explicit legacy role aliases and permission helper exist; stable role IDs, comprehensive action checks and full escalation matrix are incomplete. |
| 6 | SQL/database security | PARTIAL | Reviewed relevant queries; values parameterized in new code; no full SQL audit, production backup/restore, or data migration. |
| 7 | Wallet/purchase integrity | PARTIAL | Atomic/idempotent purchase and report-reward ledger, nonnegative wallets, durable events and outbox worker exist. Production balance migration/cutover remains blocked. |
| 8 | XSS/frontend security | VERIFIED LOCALLY | Owner/Mini App use DOM text APIs; sink scan is clean; CSP is present; real-browser visual and AX checks passed. Live proxy/browser security headers remain a staging gate. |
| 9 | Source/file exposure | PARTIAL | Owner JS/CSS routes now resolve through a strict allowlist; traversal/unlisted asset regression passes. No live HTTP exposure test against Render or all path variants. |
| 10 | HTTP/API security | PARTIAL | V1 size/content checks for auth, common errors/headers; CORS/proxy/SSRF/concurrency/timeout and infrastructure request-smuggling review remains. |
| 11 | Rate limiting | PARTIAL | Bounded in-memory limiter on selected auth/Mini App paths; not centrally applied to all routes; no shared Redis or per-action coverage. |
| 12 | Security headers | PARTIAL | V1 and Mini App headers/CSP added; actual HTTPS browser behavior and proxy HSTS behavior unverified. |
| 13 | Audit logging | PARTIAL | Capped SQLite audit logs Owner auth/session, successful Owner GET access, denials, step-up, session revocation, reconciliation dry-runs and alert acknowledgements. Full business coverage and tamper-evident/external retention remain absent. |
| 14 | Security dashboard | PARTIAL | Owner-only active sessions/events are displayed; revocation of other sessions requires CSRF plus fresh TOTP. Broader legacy security telemetry remains incomplete. |
| 15 | Google Sheets | PARTIAL | Diagnostics, compare-and-set role/point sync and real read-only Sheets-vs-wallet reconciliation exist. Production quota behavior and cutover remain unverified. |
| 16 | Bot improvements | PARTIAL | Existing commands/handlers/callbacks/FSM retained; bounded bot counters and durable outbox are added. Full live Telegram failure testing remains. |
| 17 | Additional APIs | PARTIAL | Core read registry and requested safe report/purchase/role writes are real. Endpoints without an authoritative safe contract are not registered. |
| 18 | Database migrations | PARTIAL | Additive idempotent init migration and local restore/count drill exist; no production conversion or rollback rehearsal. |
| 19 | Dependency security | VERIFIED LOCALLY | Exact production lock, dev lock, 34-component CycloneDX SBOM, pip-audit (no known vulnerabilities), Bandit (zero medium/high) and custom SAST pass. Artifact hashes/signatures remain absent. |
| 20 | Automated tests | PARTIAL | Local unit/integration/security/concurrency tests pass; coverage does not span all listed threats, bot commands or external integrations. |
| 21 | Render deployment/config | PARTIAL | `render.yaml` reviewed; current `/health` retained; no Render deployment or live configuration check. |
| 22 | CI/CD security | IMPLEMENTED | GitHub Actions runs locked install, compile, custom SAST, Bandit, pip-audit, tests and SBOM reproducibility. Remote CI execution is not available in this non-git workspace. |
| 23 | Performance | PARTIAL | Local route and database paths reviewed; no load/profile test, N+1 audit or multi-instance measurement. |
| 24 | Documentation | PARTIAL | Required docs exist and are being updated; API and operations details still need full route-by-route completion. |
| 25 | Compatibility | PARTIAL | Legacy handlers/routes/sheets mappings are preserved in source and regression suite passes; live Sheets and production role contract remain unverified. Server 92 is now canonical in domain-facing code; the legacy Render hostname is retained for URL compatibility. |
| 26 | Acceptance criteria | BLOCKED | Several release-critical criteria remain unverified or incomplete. |
| 27 | Ordered execution | VERIFIED LOCALLY | Each implemented stage had targeted and full regression gates; production cutover/gates remain separate. |
| 28 | Release ZIP | CANDIDATE ONLY | Rebuild only after final local checks; production gate failures must be disclosed; no claim of release-ready. |
| 29 | Zero-data-loss policy | BLOCKED | No production DB/Sheets access, backup or restore drill; no migration/cutover performed. |
| 30 | Backward-compatibility contract | PARTIAL | Compatibility matrix exists; exhaustive HTTP/commands/callbacks/FSM/Sheets contract and characterization tests are incomplete. |
| 31 | Safe refactoring | PARTIAL | Strangler/additive design used; further service extraction and broader baseline contract tests remain. |
| 32 | Feature flags | PARTIAL | Existing flags are default-off; deployment config and full flag behavior/rollback tests remain. |
| 33 | Modern security standards | NOT VERIFIED | Threat model and dated version-by-version OWASP/NIST/CISA mapping not completed. |
| 34 | Supply chain | PARTIAL | Lockfiles, SBOM and scanners are verified; hash-locked artifacts/signatures and release signing remain. |
| 35 | Security regression | PARTIAL | Added replay, RBAC, financial/idempotency, owner/CSRF and ownership tests; listed SSRF/CSRF/filesystem/role and concurrency matrix incomplete. |
| 36 | Owner control panel | PARTIAL | Protected `/owner` and allowlisted auth exist; dedicated permission vocabulary is not integrated throughout all owner APIs. |
| 37 | Owner authentication | PARTIAL | TOTP MFA, secure session rotation/revocation and CSRF exist. Privileged actions require a fresh atomically single-use TOTP step. WebAuthn/passkeys and tamper-evident audit remain missing. |
| 38 | Owner overview | PARTIAL | Real local counts, wallet state, Sheets, bot and safe Render process metadata are shown; external durable time-series remain unavailable. |
| 39 | Bot analytics | PARTIAL | Protected endpoint/UI expose real bounded update/command/error/user/latency counters; counters reset per process and are not durable/distributed. |
| 40 | API monitoring | PARTIAL | Bounded current-process sample and percentiles; not durable/distributed, no full filters or request method/auth-failure metrics. |
| 41 | Security center | PARTIAL | Owner login failures/replays/denials, owner API denials, and active owner sessions are displayed; file probes, role/session changes and legacy initData failures are not fully instrumented. |
| 42 | Database monitoring | PARTIAL | Read-only DB probe and table aggregates; migration/backup/restore/connection/transaction metrics unavailable. |
| 43 | Sheets monitoring | PARTIAL | UI/API show measured process-local requests, errors, last success/error, latency and cache state. Quota, durable sync/conflict journal and safe retry remain unavailable. |
| 44 | Financial integrity | PARTIAL | Local aggregates/mismatch checks and real read-only Sheets-vs-ledger reconciliation exist. Production comparison and cutover remain blocked. |
| 45 | Alert center | PARTIAL | Local pending/reconciliation/mismatch/outbox alerts and MFA-protected audited acknowledgement exist. Deduplication, durable suppression and Telegram delivery remain absent. |
| 46 | Render monitoring | PARTIAL | Safe Render environment metadata is shown; Render API time-series/deploy metrics require separate credentials/integration. |
| 47 | Owner UI | VERIFIED LOCALLY | All ten sections render protected measured/unavailable states; actions require fresh MFA; real-browser visual/AX navigation passed. Console/network/performance DevTools trace remains staging work. |
| 48 | Owner API | PARTIAL | All ten target GET paths plus session revoke, dry-run reconciliation and alert acknowledgement are registered with Owner auth; mutations require CSRF, rate limit, fresh TOTP and audit. External/durable data sources remain incomplete. |
| 49 | Observability | PARTIAL | Bounded HTTP, bot and Sheets process metrics exist; no durable shared backend/tracing. |
| 50 | Safe recovery | PARTIAL | Bounded outbox worker with retry/backoff and idempotent compare-and-set sync exists; no automatic destructive repair/cutover. |
| 51 | Backup/DR | VERIFIED LOCALLY | Fixture backup/restore integrity and row counts pass; production offsite backup, RPO/RTO and staging drill remain blocked. |
| 52 | Release safety gates | BLOCKED | G13 restore-tested backup, G15 production authorization and other unverified gates fail; no READY claim. |
| 53 | Final deliverables | PARTIAL | Required docs, code, tests, lock/SBOM and candidate archive are prepared; production integrations/gates remain incomplete. |
| 54 | Absolute priority | FOLLOWED | No production deployment, live Sheets write, destructive migration or claim of absolute security. |

## API coverage note

Only routes backed by source-of-truth/business logic are registered. Safe report, purchase and role writes are implemented behind default-off wallet/Sheets flags. Generic PATCH, wallet adjustment and leadership v1 wrappers remain withheld where an authoritative contract is missing. Owner mutations remain limited to session revocation, audited acknowledgement and non-mutating reconciliation.
