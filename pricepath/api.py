from __future__ import annotations

import asyncio
import json
import logging
import secrets
import time
from contextlib import asynccontextmanager
from threading import Lock
from typing import Any
from uuid import uuid4

from fastapi import BackgroundTasks, Depends, FastAPI, Header, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from pricepath.config import settings
from pricepath.db import connect, fetch_all, init_db, utc_now
from pricepath.pipeline import generate_price_alerts, run_sync
from pricepath.services.explainer import explain_with_ai
from pricepath.services.coverage import arrivals_report, matchability_report, source_coverage_report
from pricepath.services.analytics import (
    estimate_asymmetric_pass_through,
    household_basket_impact,
    list_filters,
    load_prices,
    price_spread_summary,
    series_summaries,
)
from pricepath.simulator import emit_demo_event, seed_demo_data

logging.basicConfig(level=getattr(logging, settings.log_level.upper(), logging.INFO))
logger = logging.getLogger(__name__)


class DemoEventRequest(BaseModel):
    commodity: str = "Onion"
    shock_pct: float = Field(default=0.20, ge=0.01, le=2.0)


class ActionStatusRequest(BaseModel):
    status: str = Field(pattern="^(proposed|approved|completed|rejected|verified)$")
    outcome_notes: str = ""
    observed_value: float | None = Field(default=None, ge=0)


class BasketRequest(BaseModel):
    quantities: dict[str, float]
    geography: str
    source: str = "observed"
    comparison_days: int = Field(default=30, ge=7, le=730)


_sync_lock = Lock()
_last_manual_sync_at: float | None = None
_MANUAL_SYNC_COOLDOWN_SECONDS = 600


def _run_manual_sync(sync_id: str) -> None:
    """Background worker for a user-requested sync; the lock is acquired by the route."""
    try:
        run_sync(sync_id=sync_id)
    except Exception:
        logger.exception("Manual source sync job failed: %s", sync_id)
    finally:
        _sync_lock.release()


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    if settings.seed_demo_data:
        count = fetch_all("SELECT COUNT(*) AS n FROM price_observations WHERE source='SIMULATOR'")
        if not count or int(count[0]["n"]) == 0:
            received, saved = seed_demo_data()
            logger.info("Seeded %s explicitly synthetic demo price observations", saved)
    task = None
    if settings.auto_sync_on_start:
        task = asyncio.create_task(_scheduled_sync())
    yield
    if task:
        task.cancel()
        try:
            await task
        except asyncio.CancelledError:
            pass


async def _scheduled_sync() -> None:
    while True:
        if _sync_lock.acquire(blocking=False):
            try:
                await asyncio.to_thread(run_sync, sync_id=uuid4().hex)
            except Exception:
                logger.exception("Scheduled source sync failed")
            finally:
                _sync_lock.release()
        else:
            logger.info("Scheduled sync skipped because another source sync is already running")
        await asyncio.sleep(max(settings.sync_interval_seconds, 900))


def require_write_token(x_pricepath_write_token: str | None = Header(default=None)) -> None:
    """Protect mutating endpoints when a deployment write token is configured."""
    expected = settings.api_write_token
    if expected and not secrets.compare_digest(x_pricepath_write_token or "", expected):
        raise HTTPException(status_code=401, detail="A valid PRICEPATH write token is required.")


app = FastAPI(
    title="PRICEPATH India API",
    description="Price transmission, price persistence and household affordability analytics.",
    version="0.5.0",
    lifespan=lifespan,
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=list(settings.cors_origins),
    allow_credentials=False,
    allow_methods=["GET", "POST", "PATCH", "OPTIONS"],
    allow_headers=["Content-Type", "X-Pricepath-Write-Token"],
)


@app.get("/health")
def health() -> dict[str, Any]:
    with connect() as conn:
        total = conn.execute("SELECT COUNT(*) AS n FROM price_observations").fetchone()["n"]
        arrivals = conn.execute("SELECT COUNT(*) AS n FROM market_arrivals").fetchone()["n"]
    ceda_api_mode = "current_data_portal" if getattr(settings, "ceda_api_key", "") else "legacy_fallback"
    return {"status": "ok", "observations": total, "market_arrivals": arrivals,
            "project": "PRICEPATH India", "version": "0.5.0",
            "database": "postgresql" if settings.database_url else "sqlite",
            "ceda_api_mode": ceda_api_mode}


@app.get("/filters")
def filters() -> dict[str, list[str]]:
    return list_filters()


@app.get("/prices")
def prices(source: str = "all", commodity: str | None = None, geography: str | None = None,
           price_type: str | None = None, limit: int = 5000) -> list[dict[str, Any]]:
    frame = load_prices(source_mode=source, commodity=commodity, geography=geography, price_type=price_type)
    if frame.empty:
        return []
    frame = frame.sort_values("observed_date", ascending=False).head(min(max(limit, 1), 20000))
    frame["observed_date"] = frame["observed_date"].dt.strftime("%Y-%m-%d")
    return frame.drop(columns=["metadata_json"], errors="ignore").to_dict(orient="records")


@app.get("/analytics/series")
def analytics_series(source: str = "all") -> list[dict[str, Any]]:
    return series_summaries(source_mode=source)


@app.get("/analytics/coverage")
def analytics_coverage() -> dict[str, Any]:
    return source_coverage_report()


@app.get("/analytics/matchability")
def analytics_matchability(minimum_pairs: int = 30) -> dict[str, Any]:
    return matchability_report(minimum_pairs=min(max(minimum_pairs, 5), 500))


@app.get("/market-arrivals")
def market_arrivals(commodity: str | None = None, geography: str | None = None,
                    limit: int = 1000) -> list[dict[str, Any]]:
    return arrivals_report(commodity=commodity, geography=geography, limit=limit)


@app.get("/analytics/spreads")
def analytics_spreads(source: str = "observed") -> list[dict[str, Any]]:
    return price_spread_summary(source_mode=source)


@app.get("/analytics/asymmetry")
def analytics_asymmetry(commodity: str, geography: str, source: str = "observed") -> dict[str, Any]:
    return estimate_asymmetric_pass_through(commodity, geography, source_mode=source)


@app.get("/analytics/explain")
def analytics_explain(commodity: str, geography: str | None = None, source: str = "observed",
                      price_type: str = "retail") -> dict[str, Any]:
    candidates = [row for row in series_summaries(source_mode=source)
                  if row["commodity"].casefold() == commodity.casefold() and row["price_type"] == price_type]
    if geography:
        candidates = [row for row in candidates if row["geography"] == geography]
    if not candidates:
        return {"mode": "no_data", "explanation": "No matching price series is available for the selected source and geography."}
    # Choose the series with the most observations, not a fabricated cross-geography average.
    selected = max(candidates, key=lambda row: row["observations"])
    return explain_with_ai(selected)


@app.post("/analytics/basket")
def analytics_basket(request: BasketRequest) -> dict[str, Any]:
    return household_basket_impact(request.quantities, request.geography,
                                   source_mode=request.source, comparison_days=request.comparison_days)


def _expected_sync_sources() -> list[str]:
    sources = ["DOCA_RETAIL", "DOCA_WHOLESALE"]
    if settings.ceda_enabled:
        has_ceda_key = bool(getattr(settings, "ceda_api_key", ""))
        version = "CEDA_AGMARKNET_V1" if has_ceda_key else "CEDA_AGMARKNET"
        sources.append(version + "_PRICES")
        if settings.ceda_arrivals_enabled:
            sources.append(version + "_ARRIVALS")
    return sources


@app.post("/sync", status_code=202)
def sync(background_tasks: BackgroundTasks) -> dict[str, Any]:
    """Queue a public-data refresh with a process lock and cooldown."""
    global _last_manual_sync_at
    now = time.monotonic()
    if not _sync_lock.acquire(blocking=False):
        raise HTTPException(status_code=409, detail="A source sync is already running. Follow its progress in the source activity panel.")
    if _last_manual_sync_at is not None:
        remaining = int(_MANUAL_SYNC_COOLDOWN_SECONDS - (now - _last_manual_sync_at))
        if remaining > 0:
            _sync_lock.release()
            raise HTTPException(status_code=429, detail=f"A source check was started recently. Try again in about {remaining} seconds.")
    _last_manual_sync_at = now
    sync_id = uuid4().hex
    try:
        background_tasks.add_task(_run_manual_sync, sync_id)
    except Exception:
        _sync_lock.release()
        raise
    return {
        "sync_id": sync_id,
        "status": "queued",
        "started_at": utc_now(),
        "expected_sources": _expected_sync_sources(),
        "message": "The official sources are being checked one by one. You can keep using the dashboard.",
    }


@app.get("/sync/status/{sync_id}")
def sync_status(sync_id: str) -> dict[str, Any]:
    """Return each source's current state for one sync ID."""
    rows = fetch_all("SELECT * FROM source_runs ORDER BY id DESC LIMIT 200")
    matched: list[dict[str, Any]] = []
    for row in rows:
        try:
            details = json.loads(row.get("details_json") or "{}")
        except (TypeError, ValueError):
            details = {}
        if details.get("sync_id") != sync_id:
            continue
        matched.append({
            "id": row["id"],
            "source": row["source"],
            "status": row["status"],
            "started_at": row["started_at"],
            "finished_at": row["finished_at"],
            "records_received": row["records_received"],
            "records_saved": row["records_saved"],
            "error_message": row["error_message"],
            "first_observed_date": details.get("first_observed_date"),
            "last_observed_date": details.get("last_observed_date"),
            "duration_ms": details.get("duration_ms"),
            "message": details.get("message"),
        })
    expected = _expected_sync_sources()
    by_source = {item["source"]: item for item in matched}
    ordered = [by_source[name] for name in expected if name in by_source]
    completed = sum(item["status"] != "running" for item in ordered)
    all_present = all(name in by_source for name in expected)
    still_running = any(item["status"] == "running" for item in ordered)
    if all_present and not still_running:
        status = "complete_with_errors" if any(
            item["status"] == "failed" for item in ordered
        ) else "complete"
    elif ordered:
        status = "running"
    else:
        status = "queued"
    return {
        "sync_id": sync_id,
        "status": status,
        "expected_sources": expected,
        "completed_sources": completed,
        "total_sources": len(expected),
        "progress_percent": round(completed / len(expected) * 100) if expected else 100,
        "sources": ordered,
    }


@app.post("/demo/event", dependencies=[Depends(require_write_token)])
def demo_event(request: DemoEventRequest) -> dict[str, Any]:
    event = emit_demo_event(request.commodity, request.shock_pct)
    event["new_alerts"] = generate_price_alerts(source_mode="simulated")
    return event


@app.get("/alerts")
def alerts(status: str | None = None, limit: int = 100) -> list[dict[str, Any]]:
    sql = "SELECT * FROM alerts"
    params: tuple[Any, ...] = ()
    if status:
        sql += " WHERE status=?"
        params = (status,)
    sql += " ORDER BY created_at DESC LIMIT ?"
    params = (*params, min(max(limit, 1), 500))
    return fetch_all(sql, params)


@app.get("/actions")
def actions(limit: int = 100) -> list[dict[str, Any]]:
    return fetch_all("SELECT * FROM actions ORDER BY created_at DESC LIMIT ?", (min(max(limit, 1), 500),))


@app.patch("/actions/{action_id}", dependencies=[Depends(require_write_token)])
def update_action(action_id: int, request: ActionStatusRequest) -> dict[str, Any]:
    with connect() as conn:
        cur = conn.execute(
            "UPDATE actions SET status=?, outcome_notes=?, observed_value=COALESCE(?, observed_value) WHERE id=?",
            (request.status, request.outcome_notes, request.observed_value, action_id),
        )
        if cur.rowcount == 0:
            raise HTTPException(status_code=404, detail="Action not found")
        row = conn.execute("SELECT * FROM actions WHERE id=?", (action_id,)).fetchone()
        return dict(row)


@app.get("/metrics")
def metrics() -> dict[str, Any]:
    with connect() as conn:
        total = conn.execute("SELECT COUNT(*) AS n FROM price_observations").fetchone()["n"]
        observed = conn.execute("SELECT COUNT(*) AS n FROM price_observations WHERE is_simulated=0").fetchone()["n"]
        simulated = conn.execute("SELECT COUNT(*) AS n FROM price_observations WHERE is_simulated=1").fetchone()["n"]
        arrivals = conn.execute("SELECT COUNT(*) AS n FROM market_arrivals WHERE is_simulated=0").fetchone()["n"]
        failures = conn.execute("SELECT COUNT(*) AS n FROM source_runs WHERE status='failed'").fetchone()["n"]
        quality = conn.execute("SELECT COUNT(*) AS n FROM data_quality_issues WHERE resolved=0").fetchone()["n"]
    runs = fetch_all("SELECT details_json FROM source_runs WHERE status='success' ORDER BY id DESC LIMIT 50")
    latencies = []
    for run in runs:
        try:
            duration = float(json.loads(run["details_json"]).get("duration_ms"))
            latencies.append(duration)
        except (TypeError, ValueError, AttributeError):
            continue
    return {
        "observations_total": total, "observed_observations": observed, "simulated_observations": simulated,
        "observed_market_arrivals": arrivals,
        "source_run_failures": failures, "unresolved_quality_issues": quality,
        "mean_ingestion_duration_ms_last_50_successes": (sum(latencies) / len(latencies)) if latencies else None,
        "successful_source_runs_sampled": len(latencies),
    }


@app.get("/sources/runs")
def source_runs(limit: int = 50) -> list[dict[str, Any]]:
    return fetch_all("SELECT * FROM source_runs ORDER BY id DESC LIMIT ?", (min(max(limit, 1), 200),))


@app.get("/quality/issues")
def quality_issues(limit: int = 100) -> list[dict[str, Any]]:
    return fetch_all("SELECT * FROM data_quality_issues ORDER BY id DESC LIMIT ?", (min(max(limit, 1), 500),))
