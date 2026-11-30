"""Migrations: applied once, whole, even when several requests open the base at once."""

from __future__ import annotations

import sqlite3
import threading

import pytest

from cockpit import db


def test_concurrent_connections_migrate_once(tmp_path):
    path = tmp_path / "fresh.db"
    errors: list[Exception] = []
    start = threading.Barrier(8)

    def open_it():
        try:
            start.wait()
            db.connect(path).close()
        except Exception as exc:  # collected, asserted below
            errors.append(exc)

    threads = [threading.Thread(target=open_it) for _ in range(8)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert errors == []
    conn = db.connect(path)
    versions = [row[0] for row in conn.execute("SELECT version FROM schema_version")]
    assert versions == sorted(set(versions)) and len(versions) == len(db._migration_files())


def test_a_failing_migration_leaves_nothing_behind(tmp_path, monkeypatch):
    path = tmp_path / "base.db"
    db.connect(path).close()
    last = max(v for v, _, _ in db._migration_files())
    script = "CREATE TABLE half_done (x INTEGER);\nALTER TABLE missing ADD COLUMN y TEXT;"
    broken = (last + 1, f"{last + 1}_broken.sql", script)
    monkeypatch.setattr(db, "_migration_files", lambda: [broken])
    with pytest.raises(sqlite3.Error):
        db.connect(path)
    conn = sqlite3.connect(path)
    tables = {row[0] for row in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    assert "half_done" not in tables
    assert (
        conn.execute("SELECT 1 FROM schema_version WHERE version = ?", (last + 1,)).fetchone()
        is None
    )
