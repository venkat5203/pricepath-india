import sqlite3
from contextlib import closing

import pytest

from scripts.backup_sqlite import backup_sqlite


def test_consistent_backup_and_no_overwrite(tmp_path):
    source = tmp_path / "source.db"
    target = tmp_path / "archive.db"
    with closing(sqlite3.connect(source)) as conn:
        conn.execute("CREATE TABLE price_observations (id INTEGER PRIMARY KEY, value REAL)")
        conn.execute("INSERT INTO price_observations VALUES (1, 42.5)")
        conn.commit()
    report = backup_sqlite(source, target)
    assert report["integrity"] == "ok"
    assert report["snapshot_rows"] == {"price_observations": 1}
    assert len(report["sha256"]) == 64
    with closing(sqlite3.connect(target)) as conn:
        assert conn.execute("SELECT * FROM price_observations").fetchall() == [(1, 42.5)]
    with pytest.raises(FileExistsError):
        backup_sqlite(source, target)
    with pytest.raises(FileExistsError):
        backup_sqlite(source, source)
    with pytest.raises(FileNotFoundError):
        backup_sqlite(tmp_path / "missing.db", tmp_path / "bad.db")
