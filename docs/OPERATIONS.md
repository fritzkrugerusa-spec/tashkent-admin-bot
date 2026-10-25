# Operations

Use `/health` for the legacy Render check and `/health/live` plus `/health/ready` for v1. Treat `DATA_UNAVAILABLE` as unknown, not zero. Investigate `requires_reconciliation` purchases before any manual balance adjustment. Keep production bot/Sheets credentials out of local tests.
# Owner MFA setup

Before enabling the Owner Control Center, configure `OWNER_TOTP_SECRETS_JSON` in the deployment secret store with a unique Base32 secret per numeric owner Telegram ID. Enroll each secret in a TOTP authenticator (6 digits, 30-second period) through a trusted offline setup, and keep a separately approved recovery path. Do not put real secrets in `.env.example`, source control, support tickets or logs. Without a valid configured secret, Owner login returns an authentication failure. Changes to owner IDs or TOTP secrets require review and should be performed with the dashboard disabled; active-session invalidation on MFA configuration changes is not yet implemented.
