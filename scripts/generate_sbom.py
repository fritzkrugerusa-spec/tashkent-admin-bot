from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path


def parse_lock(path: Path) -> list[dict[str, str]]:
    components = []
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith(("#", "-r ")):
            continue
        name, separator, version = line.partition("==")
        if not separator or not name or not version:
            raise ValueError(f"Unpinned requirement: {line}")
        normalized = name.strip().lower().replace("_", "-")
        components.append({
            "type": "library",
            "name": name.strip(),
            "version": version.strip(),
            "purl": f"pkg:pypi/{normalized}@{version.strip()}",
        })
    return components


def build_sbom(lock_path: Path) -> dict:
    components = parse_lock(lock_path)
    return {
        "bomFormat": "CycloneDX",
        "specVersion": "1.5",
        "serialNumber": "urn:uuid:00000000-0000-4000-8000-000000000092",
        "version": 1,
        "metadata": {
            "timestamp": datetime.now(timezone.utc).replace(microsecond=0).isoformat(),
            "component": {"type": "application", "name": "tashkent-admin-manager", "version": "0.4.0"},
            "properties": [{"name": "source.lockfile", "value": lock_path.name}],
        },
        "components": components,
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--lock", default="requirements.lock")
    parser.add_argument("--output", default="sbom.cdx.json")
    args = parser.parse_args()
    lock_path = Path(args.lock).resolve()
    output = Path(args.output).resolve()
    output.write_text(json.dumps(build_sbom(lock_path), ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
