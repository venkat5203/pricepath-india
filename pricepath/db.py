from __future__ import annotations

import json
import math
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Iterable

from pricepath.config import settings

SCHEMA = """
PRAGMA journal_mode=WAL;
PRAGMA foreign_keys=ON;
CREATE TABLE IF NOT EXISTS price_observations (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    source TEXT NOT NULL,
    source_record_id TEXT NOT NULL,
    observed_date TEXT NOT NULL,
    commodity TEXT NOT NULL,
    geography TEXT NOT NULL,
    price_type TEXT NOT NULL,
    price_value REAL NOT NULL CHECK(price_value >= 0),
    base_unit TEXT NOT NULL,
    source_unit TEXT NOT NULL,
    market_level TEXT NOT NULL,
    is_simulated INTEGER NOT NULL DEFAULT 0,
    retrieved_at TEXT NOT NULL,
    quality_status TEXT NOT NULL DEFAULT 'valid',
    quality_notes TEXT NOT NULL DEFAULT '',
    metadata_json TEXT NOT NULL DEFAULT '{}',
    UNIQUE(source, source_record_id)
);
CREATE INDEX IF NOT EXISTS idx_prices_lookup
    ON price_observations(commodity, geography, price_type, observed_date);
CREATE INDEX IF NOT EXISTS idx_prices_source ON price_observations(source, is_simulated);

CREATE TABLE IF NOT EXISTS market_arrivals (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    source TEXT NOT NULL,
    source_record_id TEXT NOT NULL,
    observed_date TEXT NOT NULL,
    commodity TEXT NOT NULL,
    geography TEXT NOT NULL,
    quantity_value REAL NOT NULL CHECK(quantity_value > 0),
    source_unit TEXT NOT NULL,
    market_level TEXT NOT NULL,
    is_simulated INTEGER NOT NULL DEFAULT 0,
    retrieved_at TEXT NOT NULL,
    metadata_json TEXT NOT NULL DEFAULT '{}',
    UNIQUE(source, source_record_id)
);
CREATE INDEX IF NOT EXISTS idx_arrivals_lookup
    ON market_arrivals(commodity, geography, observed_date);

CREATE TABLE IF NOT EXISTS source_runs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    source TEXT NOT NULL,
    started_at TEXT NOT NULL,
    finished_at TEXT,
    status TEXT NOT NULL,
    records_received INTEGER NOT NULL DEFAULT 0,
    records_saved INTEGER NOT NULL DEFAULT 0,
    error_message TEXT NOT NULL DEFAULT '',
    details_json TEXT NOT NULL DEFAULT '{}'
);

CREATE TABLE IF NOT EXISTS data_quality_issues (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    detected_at TEXT NOT NULL,
    source TEXT NOT NULL,
    issue_type TEXT NOT NULL,
    severity TEXT NOT NULL,
    record_ref TEXT NOT NULL,
    description TEXT NOT NULL,
    resolved INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS alerts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    created_at TEXT NOT NULL,
    severity TEXT NOT NULL,
    commodity TEXT NOT NULL,
    geography TEXT NOT NULL,
    code TEXT NOT NULL,
    message TEXT NOT NULL,
    evidence_json TEXT NOT NULL DEFAULT '{}',
    is_simulated INTEGER NOT NULL DEFAULT 0,
    status TEXT NOT NULL DEFAULT 'open'
);

CREATE TABLE IF NOT EXISTS feedback_votes (
    vote_id TEXT PRIMARY KEY,
    day BIGINT NOT NULL,
    mode TEXT NOT NULL,
    rating TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_feedback_day ON feedback_votes(day);
CREATE TABLE IF NOT EXISTS feedback_daily_limits (
    day BIGINT PRIMARY KEY,
    vote_count INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS sync_control (
    scope TEXT PRIMARY KEY,
    sync_id TEXT NOT NULL,
    last_started_at BIGINT NOT NULL,
    lease_until BIGINT NOT NULL,
    active INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS ai_request_buckets (
    bucket TEXT PRIMARY KEY,
    request_count INTEGER NOT NULL,
    expires_at BIGINT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_ai_buckets_expiry ON ai_request_buckets(expires_at);
CREATE TABLE IF NOT EXISTS actions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    created_at TEXT NOT NULL,
    alert_id BIGINT,
    action_type TEXT NOT NULL,
    title TEXT NOT NULL,
    description TEXT NOT NULL,
    expected_metric TEXT NOT NULL DEFAULT '',
    baseline_value REAL,
    observed_value REAL,
    status TEXT NOT NULL DEFAULT 'proposed',
    outcome_notes TEXT NOT NULL DEFAULT '',
    is_simulated INTEGER NOT NULL DEFAULT 0,
    FOREIGN KEY(alert_id) REFERENCES alerts(id)
);
"""


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def database_path() -> Path:
    path = settings.database_path
    path.parent.mkdir(parents=True, exist_ok=True)
    return path


class PostgresConnection:
    """Small compatibility adapter for the existing parameterized SQL helpers."""

    def __init__(self, connection):
        self.connection = connection

    def execute(self, query: str, params: tuple[Any, ...] = ()):
        # The application SQL contains positional question-mark placeholders only.
        return self.connection.execute(query.replace("?", "%s"), params)


@contextmanager
def connect():
    if settings.database_url:
        import psycopg
        from psycopg.rows import dict_row

        raw = psycopg.connect(
            settings.database_url,
            sslmode="require",
            connect_timeout=15,
            row_factory=dict_row,
        )
        try:
            yield PostgresConnection(raw)
            raw.commit()
        except Exception:
            raw.rollback()
            raise
        finally:
            raw.close()
        return

    conn = sqlite3.connect(database_path(), timeout=30)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys=ON")
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db() -> None:
    with connect() as conn:
        if settings.database_url:
            postgres_schema = SCHEMA.replace("PRAGMA journal_mode=WAL;", "").replace(
                "PRAGMA foreign_keys=ON;", ""
            ).replace("INTEGER PRIMARY KEY AUTOINCREMENT", "BIGINT GENERATED BY DEFAULT AS IDENTITY PRIMARY KEY")
            for statement in postgres_schema.split(";"):
                if statement.strip():
                    conn.execute(statement)
            # Forward-only migration for databases created before the simulation flag.
            conn.execute("ALTER TABLE alerts ADD COLUMN IF NOT EXISTS is_simulated INTEGER NOT NULL DEFAULT 0")
            conn.execute("ALTER TABLE actions ADD COLUMN IF NOT EXISTS is_simulated INTEGER NOT NULL DEFAULT 0")
            return

        conn.executescript(SCHEMA)
        # Small forward-only schema migrations for existing local databases.
        alert_columns = {row[1] for row in conn.execute("PRAGMA table_info(alerts)").fetchall()}
        if "is_simulated" not in alert_columns:
            conn.execute("ALTER TABLE alerts ADD COLUMN is_simulated INTEGER NOT NULL DEFAULT 0")
        action_columns = {row[1] for row in conn.execute("PRAGMA table_info(actions)").fetchall()}
        if "is_simulated" not in action_columns:
            conn.execute("ALTER TABLE actions ADD COLUMN is_simulated INTEGER NOT NULL DEFAULT 0")


def insert_observations(records: Iterable[dict[str, Any]]) -> tuple[int, int]:
    received = 0
    saved = 0
    now = utc_now()
    with connect() as conn:
        for record in records:
            received += 1
            required = [
                "source", "source_record_id", "observed_date", "commodity", "geography",
                "price_type", "price_value", "base_unit", "source_unit", "market_level",
            ]
            missing = [key for key in required if record.get(key) in (None, "")]
            if missing:
                conn.execute(
                    """INSERT INTO data_quality_issues
                       (detected_at, source, issue_type, severity, record_ref, description)
                       VALUES (?, ?, 'missing_required_field', 'high', ?, ?)""",
                    (now, str(record.get("source", "unknown")), str(record.get("source_record_id", "")),
                     f"Missing required fields: {', '.join(missing)}"),
                )
                continue
            try:
                price = float(record["price_value"])
                if not math.isfinite(price) or price <= 0:
                    raise ValueError("price must be positive")
                # Reject implausible dates rather than silently storing malformed data.
                datetime.strptime(str(record["observed_date"]), "%Y-%m-%d")
            except (TypeError, ValueError) as exc:
                conn.execute(
                    """INSERT INTO data_quality_issues
                       (detected_at, source, issue_type, severity, record_ref, description)
                       VALUES (?, ?, 'invalid_value', 'high', ?, ?)""",
                    (now, str(record["source"]), str(record.get("source_record_id", "")), str(exc)),
                )
                continue
            conn.execute(
                """INSERT INTO price_observations
                   (source, source_record_id, observed_date, commodity, geography, price_type,
                    price_value, base_unit, source_unit, market_level, is_simulated, retrieved_at,
                    quality_status, quality_notes, metadata_json)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                   ON CONFLICT(source, source_record_id) DO UPDATE SET
                     observed_date=excluded.observed_date,
                     price_value=excluded.price_value,
                     commodity=excluded.commodity,
                     geography=excluded.geography,
                     price_type=excluded.price_type,
                     base_unit=excluded.base_unit,
                     source_unit=excluded.source_unit,
                     market_level=excluded.market_level,
                     is_simulated=excluded.is_simulated,
                     retrieved_at=excluded.retrieved_at,
                     quality_status=excluded.quality_status,
                     quality_notes=excluded.quality_notes,
                     metadata_json=excluded.metadata_json""",
                (
                    str(record["source"]), str(record["source_record_id"]), str(record["observed_date"]),
                    str(record["commodity"]), str(record["geography"]), str(record["price_type"]), price,
                    str(record["base_unit"]), str(record["source_unit"]), str(record["market_level"]),
                    int(bool(record.get("is_simulated", False))), now,
                    str(record.get("quality_status", "valid")), str(record.get("quality_notes", "")),
                    json.dumps(record.get("metadata", {}), ensure_ascii=False, default=str),
                ),
            )
            saved += 1
    return received, saved


def insert_market_arrivals(records: Iterable[dict[str, Any]]) -> tuple[int, int]:
    """Persist market arrival quantities separately from price observations.

    The upstream CEDA response may not expose a reliable physical unit. In that case
    the row is retained with an explicit source-unit warning and must not be compared
    or converted as if the unit were known.
    """
    received = 0
    saved = 0
    now = utc_now()
    with connect() as conn:
        for record in records:
            received += 1
            required = [
                "source", "source_record_id", "observed_date", "commodity", "geography",
                "quantity_value", "source_unit", "market_level",
            ]
            missing = [key for key in required if record.get(key) in (None, "")]
            if missing:
                conn.execute(
                    """INSERT INTO data_quality_issues
                       (detected_at, source, issue_type, severity, record_ref, description)
                       VALUES (?, ?, 'arrival_missing_required_field', 'high', ?, ?)""",
                    (now, str(record.get("source", "unknown")), str(record.get("source_record_id", "")),
                     f"Missing arrival fields: {', '.join(missing)}"),
                )
                continue
            try:
                quantity = float(record["quantity_value"])
                if not math.isfinite(quantity) or quantity <= 0:
                    raise ValueError("arrival quantity must be positive")
                datetime.strptime(str(record["observed_date"]), "%Y-%m-%d")
            except (TypeError, ValueError) as exc:
                conn.execute(
                    """INSERT INTO data_quality_issues
                       (detected_at, source, issue_type, severity, record_ref, description)
                       VALUES (?, ?, 'arrival_invalid_value', 'high', ?, ?)""",
                    (now, str(record["source"]), str(record.get("source_record_id", "")), str(exc)),
                )
                continue
            conn.execute(
                """INSERT INTO market_arrivals
                   (source, source_record_id, observed_date, commodity, geography, quantity_value,
                    source_unit, market_level, is_simulated, retrieved_at, metadata_json)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                   ON CONFLICT(source, source_record_id) DO UPDATE SET
                     observed_date=excluded.observed_date,
                     quantity_value=excluded.quantity_value,
                     commodity=excluded.commodity,
                     geography=excluded.geography,
                     market_level=excluded.market_level,
                     is_simulated=excluded.is_simulated,
                     source_unit=excluded.source_unit,
                     retrieved_at=excluded.retrieved_at,
                     metadata_json=excluded.metadata_json""",
                (
                    str(record["source"]), str(record["source_record_id"]), str(record["observed_date"]),
                    str(record["commodity"]), str(record["geography"]), quantity,
                    str(record["source_unit"]), str(record["market_level"]),
                    int(bool(record.get("is_simulated", False))), now,
                    json.dumps(record.get("metadata", {}), ensure_ascii=False, default=str),
                ),
            )
            saved += 1
    return received, saved


def fetch_all(query: str, params: tuple[Any, ...] = ()) -> list[dict[str, Any]]:
    with connect() as conn:
        return [dict(row) for row in conn.execute(query, params).fetchall()]


def start_source_run(
    source: str,
    started_at: str,
    details: dict[str, Any] | None = None,
) -> int:
    """Create a visible running row before contacting an upstream source."""
    with connect() as conn:
        cur = conn.execute(
            """INSERT INTO source_runs
               (source, started_at, finished_at, status, records_received, records_saved,
                error_message, details_json)
               VALUES (?, ?, NULL, 'running', 0, 0, '', ?) RETURNING id""",
            (source, started_at, json.dumps(details or {}, default=str)),
        )
        return int(cur.fetchone()["id"])


def finish_source_run(
    run_id: int,
    status: str,
    records_received: int = 0,
    records_saved: int = 0,
    error_message: str = "",
    details: dict[str, Any] | None = None,
) -> None:
    """Finish an existing source-run row without hiding the running phase."""
    with connect() as conn:
        conn.execute(
            """UPDATE source_runs
               SET finished_at=?, status=?, records_received=?, records_saved=?,
                   error_message=?, details_json=?
               WHERE id=?""",
            (utc_now(), status, records_received, records_saved, error_message,
             json.dumps(details or {}, default=str), run_id),
        )


def record_source_run(
    source: str,
    started_at: str,
    status: str,
    records_received: int = 0,
    records_saved: int = 0,
    error_message: str = "",
    details: dict[str, Any] | None = None,
) -> int:
    """Compatibility helper for one-shot source-run records."""
    run_id = start_source_run(source, started_at, details)
    finish_source_run(run_id, status, records_received, records_saved, error_message, details)
    return run_id


def create_alert(
    severity: str,
    commodity: str,
    geography: str,
    code: str,
    message: str,
    evidence: dict[str, Any] | None = None,
    is_simulated: bool = False,
) -> int:
    with connect() as conn:
        existing = conn.execute(
            """SELECT id FROM alerts WHERE commodity=? AND geography=? AND code=? AND status='open'
               AND is_simulated=? AND created_at >= ? ORDER BY id DESC LIMIT 1""",
            (commodity, geography, code, int(is_simulated), (datetime.now(timezone.utc) - timedelta(hours=24)).isoformat()),
        ).fetchone()
        if existing:
            return int(existing["id"])
        cur = conn.execute(
            """INSERT INTO alerts (created_at, severity, commodity, geography, code, message, evidence_json, is_simulated)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?) RETURNING id""",
            (utc_now(), severity, commodity, geography, code, message,
             json.dumps(evidence or {}, default=str), int(is_simulated)),
        )
        return int(cur.fetchone()["id"])


def create_action(
    action_type: str,
    title: str,
    description: str,
    alert_id: int | None = None,
    expected_metric: str = "",
    baseline_value: float | None = None,
    is_simulated: bool = False,
) -> int:
    with connect() as conn:
        cur = conn.execute(
            """INSERT INTO actions
               (created_at, alert_id, action_type, title, description, expected_metric, baseline_value, is_simulated)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?) RETURNING id""",
            (utc_now(), alert_id, action_type, title, description, expected_metric, baseline_value, int(is_simulated)),
        )
        return int(cur.fetchone()["id"])


def record_quality_issue(source: str, issue_type: str, severity: str, record_ref: str, description: str) -> int:
    with connect() as conn:
        cur = conn.execute(
            """INSERT INTO data_quality_issues
               (detected_at, source, issue_type, severity, record_ref, description)
               VALUES (?, ?, ?, ?, ?, ?) RETURNING id""",
            (utc_now(), source, issue_type, severity, record_ref, description),
        )
        return int(cur.fetchone()["id"])
