-- Additive, reversible-by-restore migration for isolated staging only.
-- It does not copy balances from Google Sheets and must not run on production
-- without an owner-approved backup, dry-run and reconciliation.
CREATE TABLE IF NOT EXISTS purchase_events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    operation_key TEXT NOT NULL,
    event_type TEXT NOT NULL,
    detail TEXT,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX IF NOT EXISTS idx_purchase_events_operation
    ON purchase_events(operation_key, id);
CREATE TABLE IF NOT EXISTS wallets (
    telegram_user_id INTEGER PRIMARY KEY,
    balance_points INTEGER NOT NULL CHECK(balance_points >= 0),
    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS wallet_transactions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    telegram_user_id INTEGER NOT NULL,
    operation_key TEXT NOT NULL UNIQUE,
    amount_points INTEGER NOT NULL CHECK(amount_points <> 0),
    transaction_type TEXT NOT NULL,
    status TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS idempotency_keys (
    scope TEXT NOT NULL,
    operation_key TEXT NOT NULL,
    request_hash TEXT NOT NULL,
    status TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY(scope, operation_key)
);
CREATE TABLE IF NOT EXISTS outbox_events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    event_key TEXT NOT NULL UNIQUE,
    event_type TEXT NOT NULL,
    payload_json TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'pending',
    attempts INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    delivered_at TEXT
);
CREATE TABLE IF NOT EXISTS owner_sessions (
    token_hash TEXT PRIMARY KEY,
    csrf_hash TEXT NOT NULL,
    telegram_user_id INTEGER NOT NULL,
    created_at INTEGER NOT NULL,
    expires_at INTEGER NOT NULL,
    revoked_at INTEGER
);
CREATE INDEX IF NOT EXISTS idx_owner_sessions_user
    ON owner_sessions(telegram_user_id, expires_at);
CREATE TABLE IF NOT EXISTS consumed_auth_payloads (
    payload_hash TEXT PRIMARY KEY,
    expires_at INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_consumed_auth_payloads_expiry
    ON consumed_auth_payloads(expires_at);
CREATE TABLE IF NOT EXISTS consumed_owner_totp_steps (
    telegram_user_id INTEGER NOT NULL,
    time_step INTEGER NOT NULL,
    expires_at INTEGER NOT NULL,
    PRIMARY KEY(telegram_user_id, time_step)
);
CREATE INDEX IF NOT EXISTS idx_consumed_owner_totp_expiry ON consumed_owner_totp_steps(expires_at);
CREATE TABLE IF NOT EXISTS audit_events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    event_type TEXT NOT NULL,
    severity TEXT NOT NULL,
    actor_id INTEGER,
    target_id TEXT,
    request_id TEXT NOT NULL,
    result TEXT NOT NULL,
    metadata_json TEXT NOT NULL DEFAULT '{}',
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX IF NOT EXISTS idx_audit_events_created ON audit_events(id DESC);
CREATE INDEX IF NOT EXISTS idx_audit_events_type ON audit_events(event_type, id DESC);
