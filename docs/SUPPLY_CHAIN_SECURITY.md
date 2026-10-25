# Supply-chain security

Production dependencies are exactly pinned in `requirements.lock`; Render installs that file. Development/security tools are pinned separately in `requirements-dev.lock`. `sbom.cdx.json` is CycloneDX 1.5 and is reproducibly generated from the production lock by `scripts/generate_sbom.py`.

Verification on 2026-10-26:

- `pip-audit 2.9.0 -r requirements.lock`: no known vulnerabilities.
- Bandit 1.8.6 over `app` and `scripts`: zero high/medium findings after five initial medium findings were removed in code.
- `scripts/security_scan.py`: no forbidden execution primitives or embedded production-secret assignments.
- `pip check`: no broken requirements.
- CI repeats compile, custom SAST, Bandit, dependency audit, tests and SBOM reproducibility.

Residual supply-chain risk: pins do not contain artifact hashes or signatures, and advisory scanners cannot detect a newly malicious package. Review lock/SBOM changes before every release. The archive excludes `.env`, service-account JSON, databases, logs, `.git`, caches and `.audit-tools`.
