"""One database-backed source-refresh slot shared by all API workers."""
from __future__ import annotations

import time

from pricepath.db import connect, fetch_all

LEASE_SECONDS = 7200
COOLDOWN_SECONDS = 600


def acquire_sync_slot(sync_id: str, now: int | None = None) -> str:
    """Return acquired, running, or cooldown. Atomic in SQLite and PostgreSQL."""
    now = int(time.time()) if now is None else int(now)
    with connect() as conn:
        row = conn.execute(
            """INSERT INTO sync_control (scope, sync_id, last_started_at, lease_until, active)
               VALUES ('public_refresh', ?, ?, ?, 1)
               ON CONFLICT(scope) DO UPDATE SET sync_id=excluded.sync_id,
                 last_started_at=excluded.last_started_at, lease_until=excluded.lease_until, active=1
               WHERE (sync_control.active=0 OR sync_control.lease_until<=?)
                 AND sync_control.last_started_at<=?
               RETURNING sync_id""",
            (sync_id, now, now + LEASE_SECONDS, now, now - COOLDOWN_SECONDS),
        ).fetchone()
        if row is not None:
            return "acquired"
        existing = conn.execute("SELECT active, lease_until FROM sync_control WHERE scope='public_refresh'").fetchone()
        return "running" if existing and int(existing["active"]) and int(existing["lease_until"]) > now else "cooldown"


def release_sync_slot(sync_id: str) -> None:
    # Condition on ID so a delayed worker cannot release another worker's slot.
    with connect() as conn:
        conn.execute("UPDATE sync_control SET active=0 WHERE scope='public_refresh' AND sync_id=?", (sync_id,))


def latest_slot_id() -> str | None:
    rows = fetch_all("SELECT sync_id FROM sync_control WHERE scope='public_refresh'")
    return str(rows[0]["sync_id"]) if rows else None


def slot_state(sync_id: str, now: int | None = None) -> str | None:
    now = int(time.time()) if now is None else int(now)
    rows = fetch_all("SELECT active, lease_until FROM sync_control WHERE scope='public_refresh' AND sync_id=?", (sync_id,))
    if not rows:
        return None
    return "running" if int(rows[0]["active"]) and int(rows[0]["lease_until"]) > now else "interrupted"
