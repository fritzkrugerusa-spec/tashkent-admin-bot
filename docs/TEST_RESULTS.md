# Test results

Date: 2026-10-26. Runtime: bundled Python 3.12. Tests use isolated SQLite files and mocks; no production service was contacted.

## Final automated gate

- `python -m pytest -q --basetemp .pytest_tmp_release_20261026`: **107 passed in 21.79s**.
- `python -m compileall -q app scripts`: **PASS**.
- `node --check app/miniapp/static/app-v2.js`: **PASS**.
- `node --check app/miniapp/static/owner.js`: **PASS**.
- `python -m pip check`: **PASS — no broken requirements**.
- `python scripts/security_scan.py`: **PASS**.
- `pip-audit 2.9.0 -r requirements.lock --progress-spinner off`: **PASS — no known vulnerabilities**.
- `bandit 1.8.6 -r app scripts -q -ll`: **PASS — zero medium/high findings** after five initial medium findings were rewritten rather than suppressed.
- CycloneDX `sbom.cdx.json`: **34 production components**, generated from `requirements.lock`.

## Stage gates

- Canonical server 92: targeted **6 passed**, full **98 passed**.
- Normal-user sessions/legacy compatibility: targeted **12 passed**, full **100 passed**.
- Safe REST writes: targeted **10 passed**, full **101 passed**.
- Outbox and Sheets reconciliation: targeted **9 passed**, full **103 passed**.
- Telemetry and backup/restore: targeted **11 passed**, full **106 passed**.
- Report approve/reject and review fixes: targeted **8 passed**, final full **107 passed**.
- CSRF mutation experiment: intentionally adding POST to the safe-method set made the normal-session write test fail (201 instead of expected 403); source was restored and the final suite passed. This confirms the regression test detects loss of CSRF enforcement.

## Browser/accessibility QA

An isolated local preview with fixture data was opened in the in-app browser. Owner desktop overview, all ten navigation controls, Settings, Mini App home, report navigation/form and accessibility tree were inspected. Interactive controls had accessible names; heading hierarchy was corrected to track the active screen. Visual metric text no longer splits by letter. The available browser surface did not expose Chrome DevTools console/network/performance APIs, so those three checks remain unverified.

## Backup/restore drill

`tests/test_backup_restore.py` created a fixture database, copied it through the SQLite backup API, ran `PRAGMA integrity_check`, compared every table row count and verified overwrite/same-file refusal: **2 passed**. No production backup was read or restored.
