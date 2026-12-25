from __future__ import annotations

import asyncio
import json
import logging
import secrets
import time
from datetime import date, datetime, timezone, timedelta
from contextlib import asynccontextmanager
from threading import Lock
from typing import Any, Literal
from uuid import uuid4, UUID

from fastapi import BackgroundTasks, Depends, FastAPI, Header, HTTPException, Request, Response
import httpx
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from pricepath.config import settings
from pricepath.db import connect, fetch_all, init_db, utc_now
from pricepath.pipeline import generate_price_alerts, run_sync
from pricepath.services.explainer import explain_with_ai
from pricepath.services.quota import consume_explanation_quota
from pricepath.services.feedback import record_feedback
from pricepath.services.sync_slot import acquire_sync_slot, release_sync_slot, latest_slot_id, slot_state
from pricepath.services.econometrics import analyze_price_recovery, estimate_nardl
from pricepath.services.weekly import build_weekly_briefing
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


class FeedbackRequest(BaseModel):
    vote_id: UUID
    mode: Literal["ai", "evidence", "history"]
    rating: Literal["helpful", "not_helpful", "unsupported_cause"]


class ExternalExplainRequest(BaseModel):
    source_kind: Literal["poultry", "hood", "hood-vegetable", "agmarknet-rbz", "agmarknet-market"]
    commodity: str = Field(min_length=1, max_length=100)
    geography: str = Field(min_length=1, max_length=120)
    latest_price: float = Field(gt=0, le=1000000)
    base_unit: str = Field(min_length=1, max_length=40)
    report_date: str = Field(min_length=10, max_length=10)
    source: str = Field(min_length=1, max_length=120)
    context: str = Field(default="", max_length=420)
    previous_price: float | None = Field(default=None, gt=0, le=1000000)
    previous_report_date: str | None = Field(default=None, min_length=10, max_length=10)
    price_range_low: float | None = Field(default=None, gt=0, le=1000000)
    price_range_high: float | None = Field(default=None, gt=0, le=1000000)
    shop_count: int | None = Field(default=None, ge=0, le=100000)
    question: str = Field(min_length=3, max_length=420)


_sync_lock = Lock()
def _consume_explanation_budget(client_key: str) -> None:
    # A bridge secret salts the per-day client digest. When no bridge is configured,
    # conservatively share a single client bucket instead of storing raw addresses.
    secret = getattr(settings, "ai_explain_bridge_token", "")
    client = client_key if secret else "unconfigured"
    try:
        ok = consume_explanation_quota(client, secret, daily_limit=getattr(settings, "ai_daily_request_limit", 200))
    except Exception:
        logger.exception("AI quota service unavailable")
        raise HTTPException(status_code=503, detail="Explanation quota temporarily unavailable; try again later.")
    if not ok:
        raise HTTPException(status_code=429, detail="Explanation request quota reached. Please try again later.")

_weekly_brief_cache: dict[int, dict[str, Any]] = {}
_weekly_brief_cache_at: dict[int, float] = {}
_weekly_brief_lock = Lock()
_WEEKLY_BRIEF_CACHE_SECONDS = 1800

_RYTHU_BAZAAR_CACHE: dict[str, Any] | None = None
_RYTHU_BAZAAR_CACHE_AT = 0.0
_RYTHU_BAZAAR_CACHE_SECONDS = 900
_RYTHU_BAZAAR_STALE_SECONDS = 21600
_AGMARKNET_API_URL = "https://api.data.gov.in/resource/9ef84268-d588-465a-a308-a864a43d0070"
_AGMARKNET_API_KEY = "579b464db66ec23bdd000001cdc3b564546246a772a26393094f5645"


def _run_manual_sync(sync_id: str) -> None:
    """Background worker for a user-requested sync; the lock is acquired by the route."""
    try:
        run_sync(sync_id=sync_id)
    except Exception:
        logger.exception("Manual source sync job failed: %s", sync_id)
    finally:
        _weekly_brief_cache.clear()
        _weekly_brief_cache_at.clear()
        try:
            release_sync_slot(sync_id)
        except Exception:
            logger.exception("Could not release refresh slot; it expires automatically")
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
            sync_id = uuid4().hex
            try:
                status = await asyncio.to_thread(acquire_sync_slot, sync_id)
            except Exception:
                logger.exception("Could not acquire scheduled refresh slot")
                _sync_lock.release()
            else:
                if status == "acquired":
                    # The worker owns both locks until its actual thread finishes,
                    # even if cancellation interrupts the awaiting scheduler.
                    await asyncio.to_thread(_run_manual_sync, sync_id)
                else:
                    _sync_lock.release()
                    logger.info("Scheduled refresh skipped: %s", status)
        else:
            logger.info("Scheduled sync skipped because another source sync is already running")
        await asyncio.sleep(max(settings.sync_interval_seconds, 900))


def require_write_token(x_pricepath_write_token: str | None = Header(default=None)) -> None:
    """Protect mutating endpoints; fail closed on hosted database deployments."""
    expected = settings.api_write_token
    if not expected and getattr(settings, "database_url", ""):
        raise HTTPException(status_code=503, detail="Administrative actions are not configured.")
    if expected and not secrets.compare_digest(x_pricepath_write_token or "", expected):
        raise HTTPException(status_code=401, detail="A valid PRICEPATH write token is required.")


app = FastAPI(
    title="PRICEPATH India API",
    description="Price transmission, price persistence and household affordability analytics.",
    version="0.7.0",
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
    ai_mode = "gemini" if settings.gemini_api_key else (
        "local_ollama" if settings.ollama_enabled else "deterministic_fallback"
    )
    return {"status": "ok", "observations": total, "market_arrivals": arrivals,
            "project": "PRICEPATH India", "version": "0.7.0",
            "database": "postgresql" if settings.database_url else "sqlite",
            "ceda_api_mode": ceda_api_mode, "ai_mode": ai_mode, "feedback_supported": bool(getattr(settings, "ai_explain_bridge_token", ""))}


@app.get("/market-prices/rythu-bazaar")
async def market_prices_rythu_bazaar(
    response: Response,
    refresh: bool = False,
    x_pricepath_ai_bridge_token: str | None = Header(
        default=None, alias="X-Pricepath-AI-Bridge-Token"
    ),
) -> dict[str, Any]:
    """Read-only proxy for current Government of India Rythu Bazaar market reports.

    The browser-facing app uses Vercel, while its outbound network cannot reach
    api.data.gov.in from every serverless region. Render is the trusted server-side
    relay; only this fixed public dataset can be fetched by this route.
    """
    global _RYTHU_BAZAAR_CACHE, _RYTHU_BAZAAR_CACHE_AT

    expected_token = getattr(settings, "ai_explain_bridge_token", "")
    if not expected_token or not secrets.compare_digest(
        x_pricepath_ai_bridge_token or "", expected_token
    ):
        raise HTTPException(status_code=401, detail="A valid PRICEPATH service token is required.")

    now = time.monotonic()
    cached_age = now - _RYTHU_BAZAAR_CACHE_AT
    if not refresh and _RYTHU_BAZAAR_CACHE is not None and cached_age < _RYTHU_BAZAAR_CACHE_SECONDS:
        if response is not None:
            response.headers["Cache-Control"] = "private, max-age=300"
        return {**_RYTHU_BAZAAR_CACHE, "cache_status": "hit"}

    query = {
        "api-key": _AGMARKNET_API_KEY,
        "format": "json",
        "limit": "500",
        "filters[state.keyword]": "Telangana",
    }
    try:
        async with httpx.AsyncClient(timeout=20.0, follow_redirects=True) as client:
            upstream = await client.get(
                _AGMARKNET_API_URL,
                params=query,
                headers={
                    "user-agent": "PRICEPATHIndia/1.0 (consumer food-price transparency service)",
                    "accept": "application/json",
                },
            )
            upstream.raise_for_status()
            payload = upstream.json()
        records = payload.get("records") if isinstance(payload, dict) else None
        if not isinstance(records, list):
            raise ValueError("Government market feed did not return a records list.")

        result = {
            "status": "ok",
            "records": records,
            "count": len(records),
            "total": payload.get("total"),
            "updated_date": payload.get("updated_date"),
            "updated_on": payload.get("updated_on"),
            "source": "AGMARKNET via Government Open Data Platform",
        }
        _RYTHU_BAZAAR_CACHE = result
        _RYTHU_BAZAAR_CACHE_AT = time.monotonic()
        if response is not None:
            response.headers["Cache-Control"] = "private, max-age=300"
        return {**result, "cache_status": "refreshed"}
    except (httpx.HTTPError, ValueError) as exc:
        logger.warning("Rythu Bazaar source relay failed: %s", type(exc).__name__)
        if (
            _RYTHU_BAZAAR_CACHE is not None
            and cached_age < _RYTHU_BAZAAR_STALE_SECONDS
        ):
            if response is not None:
                response.headers["Cache-Control"] = "private, max-age=60"
            return {
                **_RYTHU_BAZAAR_CACHE,
                "status": "stale",
                "cache_status": "stale",
                "stale_reason": (
                    "The government publisher could not be reached; the last successfully "
                    "retrieved report is being returned with its original report date."
                ),
            }
        raise HTTPException(
            status_code=502,
            detail="The official Government of India market data source is temporarily unreachable.",
        ) from exc


@app.get("/filters")
def filters() -> dict[str, list[str]]:
    return list_filters()


@app.get("/analytics/weekly-briefing")
def analytics_weekly_briefing(window_days: int = 7) -> dict[str, Any]:
    """Return the automatic seven-day consumer price briefing."""
    window_days = min(max(window_days, 3), 14)
    now = time.monotonic()
    cached = _weekly_brief_cache.get(window_days)
    if cached and now - _weekly_brief_cache_at.get(window_days, 0) < _WEEKLY_BRIEF_CACHE_SECONDS:
        return cached
    with _weekly_brief_lock:
        now = time.monotonic()
        cached = _weekly_brief_cache.get(window_days)
        if cached and now - _weekly_brief_cache_at.get(window_days, 0) < _WEEKLY_BRIEF_CACHE_SECONDS:
            return cached
        result = build_weekly_briefing(window_days=window_days)
        _weekly_brief_cache[window_days] = result
        _weekly_brief_cache_at[window_days] = time.monotonic()
        return result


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


@app.get("/sources/status")
def public_source_status() -> dict[str, Any]:
    from pricepath.services.coverage import public_source_health
    return public_source_health()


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


@app.get("/analytics/nardl")
def analytics_nardl(commodity: str, geography: str, source: Literal["observed", "simulated"] = "observed",
                    minimum_months: int = 60, maximum_lag: int = 3,
                    start_month: str | None = None, end_month: str | None = None) -> dict[str, Any]:
    return estimate_nardl(commodity, geography, source_mode=source,
                          minimum_months=min(max(minimum_months, 60), 240),
                          maximum_lag=min(max(maximum_lag, 1), 4),
                          start_month=start_month, end_month=end_month)


@app.get("/analytics/recovery")
def analytics_recovery(commodity: str, geography: str, source: Literal["observed", "simulated"] = "observed",
                       wholesale_drop_threshold_pct: float = 5.0,
                       lookback_months: int = 3, forward_months: int = 3,
                       start_month: str | None = None, end_month: str | None = None) -> dict[str, Any]:
    return analyze_price_recovery(
        commodity, geography, source_mode=source,
        wholesale_drop_threshold_pct=min(max(wholesale_drop_threshold_pct, 1.0), 50.0),
        lookback_months=min(max(lookback_months, 2), 12),
        forward_months=min(max(forward_months, 1), 6),
        start_month=start_month, end_month=end_month,
    )


@app.get("/analytics/explain")
def analytics_explain(
    request: Request,
    commodity: str,
    geography: str | None = None,
    source: str = "observed",
    price_type: str = "retail",
    question: str | None = None,
    data_source: str | None = None,
    base_unit: str | None = None,
    expected_latest_date: str | None = None,
    expected_previous_date: str | None = None,
    x_pricepath_ai_bridge_token: str | None = Header(default=None, alias="X-Pricepath-AI-Bridge-Token"),
) -> dict[str, Any]:
    """Answer a plain-language price question using only matching observed records."""
    expected_token = getattr(settings, "ai_explain_bridge_token", "")
    if expected_token and not secrets.compare_digest(x_pricepath_ai_bridge_token or "", expected_token):
        raise HTTPException(status_code=401, detail="A valid explanation bridge token is required.")
    if not question or len(question.strip()) < 3:
        question = f"Why did {commodity} prices change?"
    if len(question) > 280:
        raise HTTPException(status_code=422, detail="Please keep the question under 280 characters.")

    forwarded_for = request.headers.get("x-forwarded-for", "")
    client_key = (
        forwarded_for.split(",", 1)[0].strip()
        if forwarded_for.strip()
        else request.client.host if request.client else "unknown"
    )
    _consume_explanation_budget(client_key)

    summaries = series_summaries(source_mode=source)
    candidates = [
        row for row in summaries
        if row["commodity"].casefold() == commodity.casefold()
    ]
    if geography:
        candidates = [row for row in candidates if row["geography"].casefold() == geography.casefold()]
    if data_source:
        candidates = [row for row in candidates if row.get("source") == data_source]
    if base_unit:
        candidates = [row for row in candidates if row.get("base_unit") == base_unit]
    if expected_latest_date:
        candidates = [row for row in candidates if row.get("latest_date") == expected_latest_date]
    if not candidates:
        requested_area = (
            "that location" if geography == "__unmatched_location__"
            else geography or "the selected area"
        )
        return {
            "mode": "no_data",
            "ai_available": False,
            "explanation": (
                f"I could not find an observed {commodity.lower()} price report for {requested_area}. "
                "I will not replace a local price with a national average."
            ),
            "evidence": None,
        }

    # Prefer the market level selected by the visitor; fall back only when it is absent.
    preferred_order = [price_type] + [
        kind for kind in ("retail", "wholesale", "mandi_modal") if kind != price_type
    ]
    wanted = next(
        (kind for kind in preferred_order
         if any(row["price_type"] == kind for row in candidates)),
        candidates[0]["price_type"],
    )
    candidates = [row for row in candidates if row["price_type"] == wanted]
    selected = max(candidates, key=lambda row: (row["latest_date"], row["observations"]))

    try:
        observation_age_days = max((date.today() - date.fromisoformat(selected["latest_date"])).days, 0)
    except (TypeError, ValueError):
        observation_age_days = None

    arrival_rows = fetch_all(
        """SELECT source, source_unit, market_level, observed_date, quantity_value
           FROM market_arrivals
           WHERE is_simulated=0 AND commodity=? AND geography=?
           ORDER BY observed_date""",
        (selected["commodity"], selected["geography"]),
    )
    arrivals_signal = None
    if arrival_rows:
        groups: dict[tuple[str, str, str], list[dict[str, Any]]] = {}
        for row in arrival_rows:
            key = (row["source"], row["source_unit"], row["market_level"])
            groups.setdefault(key, []).append(row)
        best_group = max(groups.values(), key=lambda rows: rows[-1]["observed_date"])
        latest_arrival_date = best_group[-1]["observed_date"]
        try:
            arrivals_age = max((date.today() - date.fromisoformat(latest_arrival_date)).days, 0)
        except (TypeError, ValueError):
            arrivals_age = None
        arrivals_signal = {
            "source": best_group[-1]["source"],
            "source_unit": best_group[-1]["source_unit"],
            "market_level": best_group[-1]["market_level"],
            "first_observed_date": best_group[0]["observed_date"],
            "latest_observed_date": latest_arrival_date,
            "observation_age_days": arrivals_age,
            "observations": len(best_group),
            "percentage_change": (
                ((float(best_group[-1]["quantity_value"]) - float(best_group[0]["quantity_value"]))
                 / float(best_group[0]["quantity_value"]) * 100)
                if len(best_group) > 1 and float(best_group[0]["quantity_value"]) != 0
                else None
            ),
        }

    # Give the shopper the latest report versus its previous observation,
    # not just a misleading first-to-last change across a long, gappy history.
    price_frame = load_prices(
        source_mode=source,
        commodity=selected["commodity"],
        geography=selected["geography"],
        price_type=selected["price_type"],
    )
    price_frame = price_frame[
        (price_frame["source"] == selected["source"])
        & (price_frame["base_unit"] == selected["base_unit"])
    ].sort_values("observed_date")
    price_frame = price_frame.drop_duplicates(subset=["observed_date"], keep="last")
    recent_comparison = None
    if expected_previous_date:
        previous_rows = price_frame[
            price_frame["observed_date"].dt.date.astype(str) == expected_previous_date
        ]
        latest_rows = price_frame[
            price_frame["observed_date"].dt.date.astype(str) == (expected_latest_date or selected["latest_date"])
        ]
        if previous_rows.empty or latest_rows.empty:
            return {
                "mode": "no_data",
                "ai_available": False,
                "explanation": "The exact report dates shown on this price card are no longer available together. Refresh the rates before asking for a comparison.",
                "evidence": None,
            }
        previous = previous_rows.iloc[-1]
        latest = latest_rows.iloc[-1]
        previous_price = float(previous["price_value"])
        latest_price = float(latest["price_value"])
        recent_absolute = latest_price - previous_price
        recent_comparison = {
            "previous_date": expected_previous_date,
            "previous_price": previous_price,
            "latest_date": (expected_latest_date or selected["latest_date"]),
            "latest_price": latest_price,
            "absolute_change": recent_absolute,
            "percentage_change": (
                recent_absolute / previous_price * 100 if previous_price else None
            ),
        }
    elif len(price_frame) >= 2:
        previous = price_frame.iloc[-2]
        latest = price_frame.iloc[-1]
        previous_price = float(previous["price_value"])
        latest_price = float(latest["price_value"])
        recent_absolute = latest_price - previous_price
        recent_comparison = {
            "previous_date": previous["observed_date"].date().isoformat(),
            "previous_price": previous_price,
            "latest_date": latest["observed_date"].date().isoformat(),
            "latest_price": latest_price,
            "absolute_change": recent_absolute,
            "percentage_change": (
                recent_absolute / previous_price * 100 if previous_price else None
            ),
        }


    # Only give the AI a wholesale clue when both series cover the same two report dates.
    # A nearby but different reporting window is not a fair direct comparison.
    comparable_signals = []
    if recent_comparison:
        peer_frame = load_prices(
            source_mode=source,
            commodity=selected["commodity"],
            geography=selected["geography"],
        )
        peer_frame = peer_frame[
            (peer_frame["source"] == selected["source"])
            & (peer_frame["base_unit"] == selected["base_unit"])
            & (peer_frame["price_type"] != selected["price_type"])
        ].sort_values("observed_date")
        for peer_type, peer_group in peer_frame.groupby("price_type"):
            peer_group = peer_group.drop_duplicates(subset=["observed_date"], keep="last")
            previous_date = recent_comparison["previous_date"]
            latest_date = recent_comparison["latest_date"]
            previous_rows = peer_group[
                peer_group["observed_date"].dt.date.astype(str) == previous_date
            ]
            latest_rows = peer_group[
                peer_group["observed_date"].dt.date.astype(str) == latest_date
            ]
            if previous_rows.empty or latest_rows.empty:
                continue
            peer_previous = previous_rows.iloc[-1]
            peer_latest = latest_rows.iloc[-1]
            previous_value = float(peer_previous["price_value"])
            latest_value = float(peer_latest["price_value"])
            peer_change = latest_value - previous_value
            comparable_signals.append({
                "price_type": str(peer_type),
                "source": selected["source"],
                "base_unit": selected["base_unit"],
                "recent_comparison": {
                    "previous_date": previous_date,
                    "latest_date": latest_date,
                    "previous_price": previous_value,
                    "latest_price": latest_value,
                    "absolute_change": peer_change,
                    "percentage_change": (
                        peer_change / previous_value * 100 if previous_value else None
                    ),
                },
            })

    evidence = {
        "commodity": selected["commodity"],
        "geography": selected["geography"],
        "recent_comparison": recent_comparison,
        "market_level": selected["price_type"],
        "source": selected["source"],
        "base_unit": selected["base_unit"],
        "earliest_date": selected["earliest_date"],
        "latest_date": selected["latest_date"],
        "earliest_price": selected["earliest_price"],
        "latest_price": selected["latest_price"],
        "absolute_change": selected["absolute_change"],
        "percentage_change": selected["percentage_change"],
        "observations": selected["observations"],
        "observation_age_days": observation_age_days,
        "comparable_signals": comparable_signals[:2],
        "arrivals_signal": arrivals_signal,
        "other_factors_not_verified": [
            "weather and rainfall",
            "transport and fuel costs",
            "market stocks and arrivals from other locations",
            "consumer demand and local retail conditions",
        ],
    }
    answer = explain_with_ai(evidence, question)
    answer["ai_available"] = answer.get("mode") in {"gemini", "local_ollama"}
    answer["evidence"] = evidence
    return answer


@app.get("/analytics/feedback-summary", dependencies=[Depends(require_write_token)])
def feedback_summary() -> dict[str, Any]:
    rows = fetch_all("SELECT mode, rating, COUNT(*) AS votes FROM feedback_votes GROUP BY mode, rating ORDER BY mode, rating")
    return {"rows": rows, "note": "Voluntary, anonymous structured feedback; not representative or proof of answer correctness."}


@app.post("/analytics/feedback")
def feedback(request: FeedbackRequest, x_pricepath_ai_bridge_token: str | None = Header(default=None)) -> dict[str, Any]:
    expected = getattr(settings, "ai_explain_bridge_token", "")
    if not expected or not secrets.compare_digest(x_pricepath_ai_bridge_token or "", expected):
        raise HTTPException(status_code=401, detail="A valid service token is required.")
    if request.vote_id.version != 4:
        raise HTTPException(status_code=422, detail="Invalid anonymous vote ID.")
    result = record_feedback(str(request.vote_id), request.mode, request.rating)
    if result == "limited":
        raise HTTPException(status_code=429, detail="Feedback limit reached.")
    return {"status": result}


@app.post("/analytics/explain-external")
def analytics_explain_external(
    payload: ExternalExplainRequest,
    request: Request,
    x_pricepath_ai_bridge_token: str | None = Header(default=None, alias="X-Pricepath-AI-Bridge-Token"),
) -> dict[str, Any]:
    """Explain validated poultry/shop evidence supplied by the trusted Vercel proxy."""
    expected_token = getattr(settings, "ai_explain_bridge_token", "")
    if not expected_token or not secrets.compare_digest(x_pricepath_ai_bridge_token or "", expected_token):
        raise HTTPException(status_code=401, detail="A valid explanation bridge token is required.")

    forwarded_for = request.headers.get("x-forwarded-for", "")
    client_key = (
        forwarded_for.split(",", 1)[0].strip()
        if forwarded_for.strip()
        else request.client.host if request.client else "unknown"
    )
    _consume_explanation_budget(client_key)

    try:
        report_date = date.fromisoformat(payload.report_date)
        age_days = max((date.today() - report_date).days, 0)
    except ValueError:
        raise HTTPException(status_code=422, detail="The publisher report date must use YYYY-MM-DD.")

    recent_comparison = None
    if payload.previous_price is not None and payload.previous_report_date:
        try:
            previous_date = date.fromisoformat(payload.previous_report_date)
            if previous_date >= report_date:
                raise ValueError
            change = payload.latest_price - payload.previous_price
            recent_comparison = {
                "previous_date": previous_date.isoformat(),
                "latest_date": report_date.isoformat(),
                "previous_price": payload.previous_price,
                "latest_price": payload.latest_price,
                "absolute_change": change,
                "percentage_change": change / payload.previous_price * 100,
                "comparison_days": (report_date - previous_date).days,
            }
        except ValueError:
            raise HTTPException(status_code=422, detail="The previous report date must be earlier than the latest report date.")

    evidence: dict[str, Any] = {
        "commodity": payload.commodity.strip(),
        "geography": payload.geography.strip(),
        "base_unit": payload.base_unit.strip(),
        "price_type": (
            "reported_market_modal" if payload.source_kind in {"agmarknet-rbz", "agmarknet-market"}
            else "retail_shop_snapshot" if payload.source_kind in {"hood", "hood-vegetable"}
            else "trade_reference"
        ),
        "market_level": (
            "reported_market" if payload.source_kind in {"agmarknet-rbz", "agmarknet-market"}
            else "local_retail_snapshot" if payload.source_kind in {"hood", "hood-vegetable"}
            else "poultry_trade_reference"
        ),
        "source": payload.source.strip(),
        "source_kind": payload.source_kind,
        "latest_price": payload.latest_price,
        "latest_date": report_date.isoformat(),
        "observation_age_days": age_days,
        "recent_comparison": recent_comparison,
        "source_context": payload.context.strip(),
        "price_range_low": payload.price_range_low,
        "price_range_high": payload.price_range_high,
        "shop_count": payload.shop_count,
    }
    result = explain_with_ai(evidence, payload.question.strip())
    result["ai_available"] = result.get("mode") in {"gemini", "local_ollama"}
    result["evidence"] = evidence
    return result


@app.post("/analytics/basket")
def analytics_basket(request: BasketRequest) -> dict[str, Any]:
    return household_basket_impact(request.quantities, request.geography,
                                   source_mode=request.source, comparison_days=request.comparison_days,
                                   as_of_date=datetime.now(timezone(timedelta(hours=5, minutes=30))).date().isoformat() if request.source == "observed" else None)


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
    """Queue a public-data refresh with a distributed lease and cooldown."""
    if not _sync_lock.acquire(blocking=False):
        raise HTTPException(status_code=409, detail="A source sync is already running. Follow its progress in the source activity panel.")
    sync_id = uuid4().hex
    try:
        status = acquire_sync_slot(sync_id)
    except Exception:
        _sync_lock.release()
        logger.exception("Shared refresh slot unavailable")
        raise HTTPException(status_code=503, detail="Source refresh temporarily unavailable.")
    if status != "acquired":
        _sync_lock.release()
        if status == "running":
            raise HTTPException(status_code=409, detail="A source sync is already running.")
        raise HTTPException(status_code=429, detail="A source check started recently. Try again in about ten minutes.")
    try:
        background_tasks.add_task(_run_manual_sync, sync_id)
    except Exception:
        try:
            release_sync_slot(sync_id)
        finally:
            _sync_lock.release()
        raise
    return {
        "sync_id": sync_id,
        "status": "queued",
        "started_at": utc_now(),
        "expected_sources": _expected_sync_sources(),
        "message": "The official sources are being checked one by one. You can keep using the dashboard.",
    }


def _public_source_error(error: Any) -> str:
    """Never expose arbitrary exception strings, URLs or query credentials."""
    if not error:
        return ""
    text = str(error).casefold()
    if "timeout" in text or "timed out" in text:
        return "Upstream timeout"
    if "429" in text or "rate limit" in text:
        return "Publisher rate limit"
    if "401" in text or "403" in text:
        return "Publisher authorization unavailable"
    return "Source request failed; details available in private operational logs."


def _public_source_details(row: dict[str, Any]) -> dict[str, Any]:
    try:
        details = json.loads(row.get("details_json") or "{}")
        if not isinstance(details, dict):
            details = {}
    except (TypeError, ValueError):
        details = {}
    allowed = {key: details[key] for key in ("sync_id", "first_observed_date", "last_observed_date", "duration_ms") if key in details}
    if details.get("message"):
        allowed["message"] = "Source reported a status update."
    return allowed


@app.get("/sync/status/{sync_id}")
def sync_status(sync_id: str) -> dict[str, Any]:
    """Return each source's current state for one sync ID."""
    rows = fetch_all("SELECT * FROM source_runs ORDER BY id DESC LIMIT 200")
    matched: list[dict[str, Any]] = []
    for row in rows:
        details = _public_source_details(row)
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
            "error_message": _public_source_error(row["error_message"]),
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
    else:
        lease = slot_state(sync_id)
        # An interrupted worker may fail before all source-run rows were written.
        if lease == "interrupted":
            status = "complete_with_errors"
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


@app.get("/sync/latest")
def latest_sync_status() -> dict[str, Any]:
    """Return the newest known refresh so schedulers can attach to an existing run."""
    sync_id = latest_slot_id()
    if sync_id:
        return sync_status(sync_id)
    rows = fetch_all(
        "SELECT details_json FROM source_runs ORDER BY id DESC LIMIT 200"
    )
    for row in rows:
        try:
            details = json.loads(row.get("details_json") or "{}")
        except (TypeError, ValueError):
            continue
        sync_id = details.get("sync_id")
        if sync_id:
            return sync_status(str(sync_id))
    return {
        "sync_id": None,
        "status": "idle",
        "expected_sources": _expected_sync_sources(),
        "completed_sources": 0,
        "total_sources": len(_expected_sync_sources()),
        "progress_percent": 0,
        "sources": [],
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
    rows = fetch_all("SELECT * FROM source_runs ORDER BY id DESC LIMIT ?", (min(max(limit, 1), 200),))
    return [{**row, "error_message": _public_source_error(row.get("error_message")),
             "details_json": json.dumps(_public_source_details(row))} for row in rows]


@app.get("/quality/issues")
def quality_issues(limit: int = 100) -> list[dict[str, Any]]:
    rows = fetch_all("SELECT * FROM data_quality_issues ORDER BY id DESC LIMIT ?", (min(max(limit, 1), 500),))
    return [{**row, "description": "Quality issue recorded; detailed diagnostics are private."} for row in rows]

@app.get("/analytics/smart-deals")
def analytics_smart_deals():
    from pricepath.services.deals import smart_deals
    return smart_deals()
