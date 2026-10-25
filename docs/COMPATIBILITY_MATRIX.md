# Compatibility matrix

| Component | Old behavior | New behavior | Compatible | Test result | Notes |
|---|---|---|---|---|---|
| Telegram bot commands | aiogram handlers in `app/handlers/*` | Preserve handlers; share services incrementally | Yes (source preserved) | Regression tests pass; production bot not contacted | No command removal authorized |
| Callback data | `grant:*`, `buy:*`, `purchase:*`, `broadcast:*`, `staff:*`, `review:*` | Preserve and validate; add v1 operation keys | Yes (source preserved) | Existing tests pass; live Telegram unverified | Legacy callbacks are public contracts |
| FSM | Report, broadcast, staff flows | Preserve states; move logic behind services later | Yes (source preserved) | Existing tests pass; active live flows unverified | No FSM migration performed |
| Mini App routes | `/api/miniapp/*`, `/app/*` | Keep adapters; add `/api/v1/*` | Yes (additive) | Legacy Mini App tests pass | Legacy JSON shapes remain unchanged |
| Telegram auth | Signed initData per `app/miniapp/auth.py` | Keep legacy validation; add one-time replay claim for owner v1 exchange | Partial | Owner/API security tests pass; legacy auth remains stateless | No global session cutover |
| Sheets admin columns | A:M mapping in `app/services/sheets.py` | Keep mapping; add sync/outbox adapter | Yes | Pending environment | No column rename |
| Balances | `points` in Sheets, process-local serialized write | Add durable ledger and controlled cutover | Not yet | Blocked until migration verification | Sheets remains legacy source until explicit cutover |
| SQLite data | reports, grants, purchases, broadcasts, staff actions, notifications | Additive migrations only | Yes in design | Pending dry-run | No delete/rename of existing tables |
| Render | `python -m pip install .`, polling, `/health` | Preserve start/health; no deploy in this task | Yes | Not run against Render | Production permission not granted |
| Server number | Owner confirmed canonical game server 92; the existing Render resource hostname contains legacy text `admin62` | Domain-facing API payloads and bot/Mini App messages use 92; Render resource name and URL are unchanged | Yes | `tests/test_server_identity.py` plus source inspection | Rename the Render resource only in a separately approved deployment plan because it changes the public URL |
