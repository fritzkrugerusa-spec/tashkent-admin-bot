import sqlite3

import pytest

from scripts.backup_restore import create_backup, verify_restore


def test_isolated_backup_restore_drill_preserves_integrity_and_counts(tmp_path):
    source = tmp_path / "source.sqlite3"
    backup = tmp_path / "backup.sqlite3"
    with sqlite3.connect(source) as connection:
        connection.execute("CREATE TABLE events(id INTEGER PRIMARY KEY, value TEXT NOT NULL)")
        connection.executemany("INSERT INTO events(value) VALUES(?)", [("one",), ("two",)])
        connection.commit()

    manifest = create_backup(source, backup)
    verification = verify_restore(source, backup)

    assert manifest["integrity"] == "ok"
    assert verification["valid"] is True
    assert verification["restored_counts"]["events"] == 2


def test_backup_refuses_overwrite_and_same_file(tmp_path):
    source = tmp_path / "source.sqlite3"
    sqlite3.connect(source).close()
    with pytest.raises(ValueError):
        create_backup(source, source)
    destination = tmp_path / "existing.sqlite3"
    destination.write_bytes(b"do-not-overwrite")
    with pytest.raises(FileExistsError):
        create_backup(source, destination)
