# Deployment notes

No deployment was performed. Render configuration remains a reference only. Enable `ENABLE_REST_API_V1` and `ENABLE_OWNER_DASHBOARD` only after staging tests, secret configuration, backup/restore verification and owner approval. Never place tokens or service-account JSON in the archive.

Owner login is fail-closed unless `OWNER_TOTP_SECRETS_JSON` is configured in the server's secret environment. It must be a JSON object mapping each numeric owner Telegram ID string to an individual Base32 TOTP secret, for example the shape `{"<owner-id>":"<BASE32_SECRET>"}`. Secrets shorter than 128 bits are rejected. Generate a unique high-entropy secret per owner using a trusted offline authenticator setup process, enroll it in a TOTP app, store it only in Render environment, and maintain an approved recovery procedure. Never commit actual values or share one secret between owners. TOTP uses 6 digits and a 30-second step. This configuration has not been applied to Render.
