# Observability

Implemented now: request IDs on v1 responses and structured exception logging without request payloads. Legacy logs are unchanged for compatibility.

Planned before production readiness: bounded metrics for HTTP status/latency, bot updates/errors, purchase states, reconciliation failures and Sheets errors. Telegram IDs and PII must not be metric labels. No fabricated Render, Sheets or bot statistics are shown in the owner panel.
