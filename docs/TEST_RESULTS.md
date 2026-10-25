# Test results

Date: 2026-10-26. Runtime: bundled Python 3.12. Tests use isolated SQLite files and mocks; no production service was contacted.

## Final automated gate

- `python -m pytest -q --basetemp .pytest_tmp_owner_design_final2`: **113 passed in 34.41s**.
- `python -m compileall -q app scripts`: **PASS**.
- `node --check app/miniapp/static/app-v2.js`: **PASS**.
- `node --check app/miniapp/static/owner.js`: **PASS**.
- `python -m pip check`: **PASS — no broken requirements**.
- `python scripts/security_scan.py`: **PASS**.
- `pip-audit 2.9.0 -r requirements.lock --progress-spinner off`: **PASS — no known vulnerabilities**.
- `bandit 1.8.6 -r app scripts -q -ll`: **PASS — zero medium/high findings** after five initial medium findings were rewritten rather than suppressed.
- CycloneDX `sbom.cdx.json`: **34 production components**, generated from `requirements.lock`.
- `python -m pip wheel . --no-deps --no-build-isolation --wheel-dir <isolated-dir>`: **PASS**, wheel built successfully.
- `python -m pip install . --no-deps --no-build-isolation --target <isolated-dir>`: **PASS**; this reproduces the Render command that previously failed on ambiguous top-level package discovery.
- Wheel content inspection: Owner/Mini App static assets are present; top-level `migrations/` is not packaged as a Python module.

## Stage gates

- Canonical server 92: targeted **6 passed**, full **98 passed**.
- Normal-user sessions/legacy compatibility: targeted **12 passed**, full **100 passed**.
- Safe REST writes: targeted **10 passed**, full **101 passed**.
- Outbox and Sheets reconciliation: targeted **9 passed**, full **103 passed**.
- Telemetry and backup/restore: targeted **11 passed**, full **106 passed**.
- Report approve/reject and review fixes: targeted **8 passed**, final full **107 passed**.
- Render packaging regression: RED confirmed two failures before configuration (`setuptools` discovery missing and `.python-version` absent); GREEN **5 passed**, final full **109 passed**.
- Owner `/start` link and Render bind regression: RED confirmed three missing interfaces; targeted **12 passed**, final full **113 passed**.
- CSRF mutation experiment: intentionally adding POST to the safe-method set made the normal-session write test fail (201 instead of expected 403); source was restored and the final suite passed. This confirms the regression test detects loss of CSRF enforcement.

## Browser/accessibility QA

An isolated local preview with fixture data was opened in the in-app browser. The redesigned Owner panel was inspected at narrow/mobile and desktop widths, including the overview line/bar charts, financial charts, all ten semantic navigation links, keyboard focus target, SVG icon rendering and mobile drawer open/close state. A horizontal overflow defect found during this pass was fixed and visually rechecked. The available browser surface did not expose Chrome DevTools console/network/performance APIs, so those three checks remain unverified.

## Backup/restore drill

`tests/test_backup_restore.py` created a fixture database, copied it through the SQLite backup API, ran `PRAGMA integrity_check`, compared every table row count and verified overwrite/same-file refusal: **2 passed**. No production backup was read or restored.
