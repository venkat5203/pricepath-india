from __future__ import annotations

import logging
import time
from datetime import datetime, timedelta, timezone
from typing import Any

import pandas as pd

from pricepath.config import settings
from pricepath.db import (
    create_action,
    create_alert,
    fetch_all,
    insert_observations,
    insert_market_arrivals,
    record_quality_issue,
    record_source_run,
    utc_now,
)
from pricepath.services.analytics import load_prices
from pricepath.sources.ceda import fetch_telangana_agmarknet, fetch_telangana_agmarknet_arrivals
from pricepath.sources.doca import fetch_doca_report

logger = logging.getLogger(__name__)


def _sync_source(source_name: str, fetcher, writer=insert_observations) -> dict[str, Any]:
    started = utc_now()
    timer_start = time.perf_counter()
    try:
        records = fetcher()
        if not records:
            elapsed_ms = round((time.perf_counter() - timer_start) * 1000, 2)
            record_source_run(source_name, started, "success_empty", details={"duration_ms": elapsed_ms})
            return {"source": source_name, "status": "success_empty", "records_received": 0, "records_saved": 0,
                    "message": "No parseable records were returned; inspect source availability or schema changes."}
        received, saved = writer(records)
        elapsed_ms = round((time.perf_counter() - timer_start) * 1000, 2)
        record_source_run(source_name, started, "success", received, saved,
                          details={"duration_ms": elapsed_ms,
                                   "first_observed_date": min((r["observed_date"] for r in records), default=None),
                                   "last_observed_date": max((r["observed_date"] for r in records), default=None)})
        return {"source": source_name, "status": "success", "records_received": received, "records_saved": saved,
                "duration_ms": elapsed_ms}
    except Exception as exc:  # source failures are isolated; other sources still run
        elapsed_ms = round((time.perf_counter() - timer_start) * 1000, 2)
        logger.exception("Source sync failed: %s", source_name)
        issue_type = "schema_drift_or_source_error" if isinstance(exc, (ValueError, KeyError, IndexError)) else "source_fetch_error"
        record_quality_issue(source_name, issue_type, "high", source_name, str(exc))
        record_source_run(source_name, started, "failed", error_message=str(exc),
                          details={"duration_ms": elapsed_ms})
        return {"source": source_name, "status": "failed", "error": str(exc), "duration_ms": elapsed_ms}


def run_sync(include_ceda: bool | None = None) -> dict[str, Any]:
    results = [
        _sync_source("DOCA_RETAIL", lambda: fetch_doca_report(settings.doca_retail_url, "retail")),
        _sync_source("DOCA_WHOLESALE", lambda: fetch_doca_report(settings.doca_wholesale_url, "wholesale")),
    ]
    ceda = settings.ceda_enabled if include_ceda is None else include_ceda
    if ceda:
        results.append(_sync_source("CEDA_AGMARKNET_PRICES", fetch_telangana_agmarknet))
        if settings.ceda_arrivals_enabled:
            results.append(_sync_source(
                "CEDA_AGMARKNET_ARRIVALS", fetch_telangana_agmarknet_arrivals,
                writer=insert_market_arrivals,
            ))
    alert_count = generate_price_alerts()
    return {"started_at": utc_now(), "sources": results, "new_alerts": alert_count}


def _create_recommendation(alert_id: int, commodity: str, code: str, latest_price: float, is_simulated: bool = False) -> None:
    if code == "retail_spike":
        title = f"Investigate the recent {commodity} retail price increase"
        description = (
            "Compare matched wholesale and mandi observations, product quality, location and reporting dates. "
            "Check procurement invoices and supplier terms before attributing the increase. "
            "For households, compare equivalent pack sizes and nearby verified sources."
        )
        metric = "Retail price change over comparison window"
    else:
        title = f"Review unusual {commodity} price movement"
        description = (
            "Validate the source observation and compare it with nearby markets and the commodity's recent history. "
            "Do not infer collusion or excessive margins from a price anomaly alone."
        )
        metric = "Observed price per normalized unit"
    if is_simulated:
        title = f"SIMULATED TEST: {title}"
        description = "This recommendation was generated from synthetic test data, not real market observations. " + description
    create_action("investigation", title, description, alert_id=alert_id,
                  expected_metric=metric, baseline_value=latest_price, is_simulated=is_simulated)


def generate_price_alerts(source_mode: str = "observed") -> int:
    """Create rule-based, auditable alerts. No external market actions are executed."""
    frame = load_prices(source_mode=source_mode)
    if frame.empty:
        return 0
    created = 0
    for (commodity, geography, price_type, unit), group in frame.groupby(
        ["commodity", "geography", "price_type", "base_unit"], dropna=False
    ):
        group = group.sort_values(["observed_date", "id"]).drop_duplicates(subset=["observed_date"], keep="last")
        if len(group) < 2:
            continue
        latest = group.iloc[-1]
        # Find a comparison observation near 30 days before the latest date.
        target = latest["observed_date"] - pd.Timedelta(days=30)
        prior = group[group["observed_date"] <= target]
        if prior.empty:
            continue
        baseline = prior.iloc[-1]
        if float(baseline["price_value"]) <= 0:
            continue
        pct = (float(latest["price_value"]) / float(baseline["price_value"]) - 1) * 100
        if pct >= 10:
            code = "retail_spike" if price_type == "retail" else "upstream_price_spike"
            message = (
                f"{commodity} {price_type} price increased {pct:.1f}% over the available ~30-day comparison "
                f"({baseline['price_value']:.2f} to {latest['price_value']:.2f} INR/{unit})."
            )
            before = fetch_all(
                """SELECT id FROM alerts WHERE commodity=? AND geography=? AND code=? AND status='open'
                   AND created_at >= ? ORDER BY id DESC LIMIT 1""",
                (commodity, geography, code, (datetime.now(timezone.utc) - timedelta(hours=24)).isoformat()),
            )
            if not before:
                if source_mode == "simulated":
                    message = "SIMULATED TEST EVENT · " + message
                alert_id = create_alert("high", commodity, geography, code, message, {
                    "comparison_start": baseline["observed_date"].date().isoformat(),
                    "comparison_end": latest["observed_date"].date().isoformat(),
                    "baseline_price": float(baseline["price_value"]),
                    "latest_price": float(latest["price_value"]),
                    "change_pct": pct,
                    "source": str(latest["source"]),
                }, is_simulated=bool(latest["is_simulated"]))
                _create_recommendation(alert_id, commodity, code, float(latest["price_value"]),
                                       is_simulated=bool(latest["is_simulated"]))
                created += 1
    return created
