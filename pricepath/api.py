from __future__ import annotations

import asyncio
import json
import logging
import secrets
from contextlib import asynccontextmanager
from typing import Any

from fastapi import Depends, FastAPI, Header, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from pricepath.config import settings
from pricepath.db import connect, fetch_all, init_db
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
        await asyncio.to_thread(run_sync)
        await asyncio.sleep(max(settings.sync_interval_seconds, 900))


def require_write_token(x_pricepath_write_token: str | None = Header(default=None)) -> None:
    """Protect mutating endpoints when a deployment write token is configured."""
    expected = settings.api_write_token
    if expected and not secrets.compare_digest(x_pricepath_write_token or "", expected):
        raise HTTPException(status_code=401, detail="A valid PRICEPATH write token is required.")


app = FastAPI(
    title="PRICEPATH India API",
    description="Price transmission, price persistence and household affordability analytics.",
    version="0.4.0",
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
    return {"status": "ok", "observations": total, "market_arrivals": arrivals,
            "project": "PRICEPATH India", "version": "0.4.0",
            "database": "postgresql" if settings.database_url else "sqlite"}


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


@app.post("/sync", dependencies=[Depends(require_write_token)])
def sync() -> dict[str, Any]:
    return run_sync()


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
