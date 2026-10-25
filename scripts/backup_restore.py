from __future__ import annotations

import argparse
import hashlib
from pathlib import Path
import re
import sqlite3
from typing import Any


def _resolved_file(path: str | Path) -> Path:
    return Path(path).expanduser().resolve()


def database_manifest(path: str | Path) -> dict[str, Any]:
    database = _resolved_file(path)
    with sqlite3.connect(database) as connection:
        integrity = connection.execute("PRAGMA integrity_check").fetchone()[0]
        tables = [
            row[0]
            for row in connection.execute(
                "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name"
            )
        ]
        counts = {table: 0 for table in tables}
        insert_pattern = re.compile(r'^INSERT INTO "([^"]+)"')
        for statement in connection.iterdump():
            match = insert_pattern.match(statement)
            if match and match.group(1) in counts:
                counts[match.group(1)] += 1
    digest = hashlib.sha256(database.read_bytes()).hexdigest()
    return {"integrity": integrity, "sha256": digest, "size": database.stat().st_size, "counts": counts}


def create_backup(source: str | Path, destination: str | Path) -> dict[str, Any]:
    source_path = _resolved_file(source)
    destination_path = _resolved_file(destination)
    if source_path == destination_path:
        raise ValueError("source and destination must differ")
    if not source_path.is_file():
        raise FileNotFoundError(source_path)
    if not destination_path.parent.is_dir():
        raise FileNotFoundError(destination_path.parent)
    if destination_path.exists():
        raise FileExistsError(destination_path)
    with sqlite3.connect(source_path) as source_db, sqlite3.connect(destination_path) as backup_db:
        source_db.backup(backup_db)
    return database_manifest(destination_path)


def verify_restore(source: str | Path, restored: str | Path) -> dict[str, Any]:
    source_manifest = database_manifest(source)
    restored_manifest = database_manifest(restored)
    counts_match = source_manifest["counts"] == restored_manifest["counts"]
    valid = restored_manifest["integrity"] == "ok" and counts_match
    return {
        "valid": valid,
        "integrity": restored_manifest["integrity"],
        "counts_match": counts_match,
        "source_counts": source_manifest["counts"],
        "restored_counts": restored_manifest["counts"],
        "restored_sha256": restored_manifest["sha256"],
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Create or verify an isolated SQLite backup.")
    subparsers = parser.add_subparsers(dest="command", required=True)
    backup_parser = subparsers.add_parser("backup")
    backup_parser.add_argument("source")
    backup_parser.add_argument("destination")
    verify_parser = subparsers.add_parser("verify")
    verify_parser.add_argument("source")
    verify_parser.add_argument("restored")
    args = parser.parse_args()
    result = create_backup(args.source, args.destination) if args.command == "backup" else verify_restore(args.source, args.restored)
    print(result)
    return 0 if result.get("valid", True) else 1


if __name__ == "__main__":
    raise SystemExit(main())
