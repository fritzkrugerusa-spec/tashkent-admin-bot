# Archive manifest — candidate

Archive name: `TASHKENT_ADMIN_MANAGER_V2_SECURE.zip`

Status: **candidate only; release gates are BLOCKED**. See `PROMPT_REQUIREMENTS_MATRIX.md` and `FINAL_REPORT.md`.

Included project content: `app/`, `docs/`, `migrations/`, `scripts/`, `tasks/`, `tests/`, `.github/workflows`, lockfiles, CycloneDX SBOM, `.env.example`, `.gitignore`, `README.md`, `CHANGELOG.md`, `CAPABILITY_MAP*.md`, `DEPLOY_RENDER.md`, `pyproject.toml`, `render.yaml`, `SPEC-*.md`, and `THIRD_PARTY_NOTICES.md`.

Excluded: `.env`, real tokens, service-account credentials, SQLite/production databases, `.git`, `.audit-tools`, caches, temporary test directories, PII logs, existing archives and build artifacts.

No production deployment, production backup, live Google Sheets write, or data migration was performed. Archive content is verified by listing exclusions and matching a post-build SHA-256 checksum. Tests, `pip check`, pip-audit, Bandit, custom SAST and SBOM generation passed; exact results are in `TEST_RESULTS.md`.
