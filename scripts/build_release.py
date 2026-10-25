from __future__ import annotations

import hashlib
from pathlib import Path
import zipfile


ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT.parent / "TASHKENT_ADMIN_MANAGER_V2_SECURE.zip"
EXCLUDED_PARTS = {".git", ".audit-tools", ".pytest_cache", ".venv", "__pycache__"}
EXCLUDED_SUFFIXES = {".pyc", ".pyo", ".sqlite", ".sqlite3", ".db", ".log", ".zip"}
REQUIRED = {
    ".python-version",
    "app/api/v1.py",
    "app/workers/outbox.py",
    "docs/FINAL_REPORT.md",
    "docs/TEST_RESULTS.md",
    "requirements.lock",
    "pyproject.toml",
    "render.yaml",
    "sbom.cdx.json",
    ".github/workflows/quality.yml",
}


def included(path: Path) -> bool:
    relative = path.relative_to(ROOT)
    if any(part in EXCLUDED_PARTS or part.startswith(".pytest_tmp") for part in relative.parts):
        return False
    if path.suffix.casefold() in EXCLUDED_SUFFIXES:
        return False
    lowered = path.name.casefold()
    if lowered == ".env" or ("service-account" in lowered and lowered.endswith(".json")):
        return False
    return path.is_file() and not path.is_symlink()


def build() -> tuple[int, str]:
    files = sorted(path for path in ROOT.rglob("*") if included(path))
    names = {path.relative_to(ROOT).as_posix() for path in files}
    missing = REQUIRED - names
    if missing:
        raise RuntimeError(f"required release files missing: {sorted(missing)}")
    temporary = OUTPUT.with_suffix(".zip.tmp")
    with zipfile.ZipFile(temporary, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as archive:
        for path in files:
            archive.write(path, path.relative_to(ROOT).as_posix())
    with zipfile.ZipFile(temporary) as archive:
        archived = set(archive.namelist())
        if REQUIRED - archived:
            raise RuntimeError("archive verification failed")
        forbidden_suffixes = tuple(EXCLUDED_SUFFIXES)
        if any(".audit-tools/" in name or "__pycache__/" in name or name.endswith(forbidden_suffixes) for name in archived):
            raise RuntimeError("forbidden release entry detected")
    temporary.replace(OUTPUT)
    digest = hashlib.sha256(OUTPUT.read_bytes()).hexdigest().upper()
    return len(files), digest


if __name__ == "__main__":
    count, sha256 = build()
    print(f"archive={OUTPUT}")
    print(f"entries={count}")
    print(f"sha256={sha256}")
