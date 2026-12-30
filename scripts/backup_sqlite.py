"""Create and verify a consistent local SQLite research backup; never overwrite."""
from __future__ import annotations

import argparse
from contextlib import closing
import hashlib
import json
import sqlite3
from pathlib import Path


def backup_sqlite(source: Path, destination: Path) -> dict:
    source, destination = source.resolve(), destination.resolve()
    if not source.is_file():
        raise FileNotFoundError(source)
    if source == destination or destination.exists():
        raise FileExistsError(destination)
    destination.parent.mkdir(parents=True, exist_ok=True)
    # Exclusive creation prevents a concurrent run from overwriting a backup.
    with destination.open("xb"):
        pass
    try:
        with closing(sqlite3.connect(source.as_uri() + "?mode=ro", uri=True)) as src:
            with closing(sqlite3.connect(destination)) as dst:
                src.backup(dst)
                result = dst.execute("PRAGMA integrity_check").fetchall()
                if result != [("ok",)]:
                    raise RuntimeError(f"Backup integrity check failed: {result}")
                tables = ("price_observations", "source_runs", "market_arrivals",
                          "data_quality_issues", "alerts", "actions")
                counts = {}
                for table in tables:
                    if dst.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (table,)).fetchone():
                        counts[table] = dst.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
        with destination.open("rb") as stream:
            checksum = hashlib.file_digest(stream, "sha256").hexdigest()
        return {"integrity": "ok", "snapshot_rows": counts, "sha256": checksum}
    except BaseException:
        # A partial archive is not a verified backup.
        destination.unlink(missing_ok=True)
        raise


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("destination", type=Path)
    args = parser.parse_args()
    print(json.dumps(backup_sqlite(args.source, args.destination), indent=2))
