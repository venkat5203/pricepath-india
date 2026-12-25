from __future__ import annotations

import logging
import math
import time
from datetime import datetime, timedelta, timezone
from typing import Any

import pandas as pd

from pricepath.config import settings
from pricepath.db import (
    create_action,
    create_alert,
    fetch_all,
    finish_source_run,
    insert_observations,
    insert_market_arrivals,
    record_quality_issue,
    record_source_run,
    start_source_run,
    utc_now,
)
from pricepath.services.analytics import load_prices
from pricepath.sources.ceda import fetch_telangana_agmarknet, fetch_telangana_agmarknet_arrivals
from pricepath.sources.ceda_portal import (
    fetch_telangana_ceda_portal_arrivals,
    fetch_telangana_ceda_portal_prices,
)
from pricepath.sources.doca import fetch_doca_report
from pricepath.sources.indiadataportal import IndiaDataPortalSource

logger = logging.getLogger(__name__)


def _sync_source(source_name: str, fetcher, writer=insert_observations,
                 sync_id: str | None = None) -> dict[str, Any]:
    started = utc_now()
    timer_start = time.perf_counter()
    details: dict[str, Any] = {"sync_id": sync_id} if sync_id else {}
    run_id = start_source_run(source_name, started, details)
    try:
        records = fetcher()
        elapsed_ms = round((time.perf_counter() - timer_start) * 1000, 2)
        if not records:
            details.update({
                "duration_ms": elapsed_ms,
                "message": "The source returned no parseable records.",
            })
            finish_source_run(run_id, "success_empty", details=details)
            return {"source": source_name, "status": "success_empty", "records_received": 0,
                    "records_saved": 0, "duration_ms": elapsed_ms,
                    "message": details["message"]}
        received, saved = writer(records)
        details.update({
            "duration_ms": elapsed_ms,
            "first_observed_date": min((r["observed_date"] for r in records), default=None),
            "last_observed_date": max((r["observed_date"] for r in records), default=None),
        })
        finish_source_run(run_id, "success", received, saved, details=details)
        return {"source": source_name, "status": "success", "records_received": received,
                "records_saved": saved, "duration_ms": elapsed_ms,
                "first_observed_date": details["first_observed_date"],
                "last_observed_date": details["last_observed_date"]}
    except Exception as exc:  # source failures are isolated; other sources still run
        elapsed_ms = round((time.perf_counter() - timer_start) * 1000, 2)
        logger.exception("Source sync failed: %s", source_name)
        issue_type = "schema_drift_or_source_error" if isinstance(exc, (ValueError, KeyError, IndexError)) else "source_fetch_error"
        record_quality_issue(source_name, issue_type, "high", source_name, str(exc))
        details.update({"duration_ms": elapsed_ms})
        finish_source_run(run_id, "failed", error_message=str(exc), details=details)
        return {"source": source_name, "status": "failed", "error": str(exc), "duration_ms": elapsed_ms}


def _sync_ceda_source(
    source_name: str,
    fetcher,
    writer=insert_observations,
    sync_id: str | None = None,
) -> dict[str, Any]:
    """Skip a recently successful monthly CEDA import without marking it failed."""
    interval_seconds = max(
        24 * 60 * 60,
        int(getattr(settings, "ceda_sync_interval_seconds", 30 * 24 * 60 * 60)),
    )
    previous = fetch_all(
        """SELECT finished_at FROM source_runs
           WHERE source=? AND status='success'
           ORDER BY id DESC LIMIT 1""",
        (source_name,),
    )
    last_success_at = None
    if previous and previous[0].get("finished_at"):
        try:
            last_success_at = datetime.fromisoformat(
                str(previous[0]["finished_at"]).replace("Z", "+00:00")
            )
            if last_success_at.tzinfo is None:
                last_success_at = last_success_at.replace(tzinfo=timezone.utc)
        except ValueError:
            last_success_at = None

    now = datetime.now(timezone.utc)
    if last_success_at is not None and (now - last_success_at).total_seconds() < interval_seconds:
        started = utc_now()
        details: dict[str, Any] = {"sync_id": sync_id} if sync_id else {}
        details.update({
            "message": (
                "CEDA Agri Market Data is updated monthly. This source was checked "
                "recently, so PRICEPATH skipped another API request."
            ),
            "last_success_at": last_success_at.isoformat(),
            "next_due_at": (last_success_at + timedelta(seconds=interval_seconds)).isoformat(),
            "refresh_interval_seconds": interval_seconds,
        })
        run_id = start_source_run(source_name, started, details)
        finish_source_run(run_id, "skipped_recent", details=details)
        return {
            "source": source_name,
            "status": "skipped_recent",
            "records_received": 0,
            "records_saved": 0,
            "duration_ms": 0,
            "message": details["message"],
            "next_due_at": details["next_due_at"],
        }

    # A 429 on the prices call also suppresses the arrivals call in this cycle
    # and prevents the next daily scheduler run from immediately hitting CEDA again.
    prefix = source_name.rsplit("_", 1)[0]
    sibling_sources = (f"{prefix}_PRICES", f"{prefix}_ARRIVALS")
    recent_failures = fetch_all(
        """SELECT source, error_message, finished_at FROM source_runs
           WHERE source IN (?, ?) AND status='failed'
           ORDER BY id DESC LIMIT 4""",
        sibling_sources,
    )
    backoff_seconds = max(
        60 * 60,
        int(getattr(settings, "ceda_rate_limit_backoff_seconds", 24 * 60 * 60)),
    )
    for failure in recent_failures:
        error = str(failure.get("error_message") or "")
        if "429" not in error:
            continue
        try:
            failed_at = datetime.fromisoformat(
                str(failure.get("finished_at") or "").replace("Z", "+00:00")
            )
            if failed_at.tzinfo is None:
                failed_at = failed_at.replace(tzinfo=timezone.utc)
        except ValueError:
            continue
        age_seconds = (now - failed_at).total_seconds()
        if 0 <= age_seconds < backoff_seconds:
            retry_at = failed_at + timedelta(seconds=backoff_seconds)
            started = utc_now()
            details = {"sync_id": sync_id} if sync_id else {}
            details.update({
                "message": (
                    "CEDA temporarily rate-limited PRICEPATH. No new CEDA request was made; "
                    "PRICEPATH will retry after the cooldown."
                ),
                "rate_limited_source": failure.get("source"),
                "rate_limited_at": failed_at.isoformat(),
                "next_retry_at": retry_at.isoformat(),
                "backoff_seconds": backoff_seconds,
            })
            run_id = start_source_run(source_name, started, details)
            finish_source_run(run_id, "skipped_rate_limited", details=details)
            return {
                "source": source_name,
                "status": "skipped_rate_limited",
                "records_received": 0,
                "records_saved": 0,
                "duration_ms": 0,
                "message": details["message"],
                "next_retry_at": details["next_retry_at"],
            }

    return _sync_source(source_name, fetcher, writer=writer, sync_id=sync_id)


def run_sync(include_ceda: bool | None = None, sync_id: str | None = None) -> dict[str, Any]:
    """Run independent official feeds and attach one ID to every source stage."""
    results = [
        _sync_source("DOCA_RETAIL", lambda: fetch_doca_report(settings.doca_retail_url, "retail"),
                     sync_id=sync_id),
        _sync_source("DOCA_WHOLESALE", lambda: fetch_doca_report(settings.doca_wholesale_url, "wholesale"),
                     sync_id=sync_id),
    ]
    ceda = settings.ceda_enabled if include_ceda is None else include_ceda
    if ceda:
        # Prefer the current token-authenticated CEDA Data Portal API when configured.
        # Keep the public legacy adapter as a fallback until the key is provisioned.
        ceda_api_key = getattr(settings, "ceda_api_key", "")
        price_fetcher = (fetch_telangana_ceda_portal_prices if ceda_api_key
                         else fetch_telangana_agmarknet)
        arrival_fetcher = (fetch_telangana_ceda_portal_arrivals if ceda_api_key
                           else fetch_telangana_agmarknet_arrivals)
        price_source = "CEDA_AGMARKNET_V1_PRICES" if ceda_api_key else "CEDA_AGMARKNET_PRICES"
        arrival_source = "CEDA_AGMARKNET_V1_ARRIVALS" if ceda_api_key else "CEDA_AGMARKNET_ARRIVALS"
        results.append(_sync_ceda_source(price_source, price_fetcher, sync_id=sync_id))
        if settings.ceda_arrivals_enabled:
            results.append(_sync_ceda_source(
                arrival_source, arrival_fetcher,
                writer=insert_market_arrivals, sync_id=sync_id,
            ))
    alert_count = generate_price_alerts()
    return {"sync_id": sync_id, "started_at": utc_now(), "sources": results, "new_alerts": alert_count}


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


def generate_price_alerts(source_mode: str = "observed", as_of_date: str | None = None) -> int:
    """Create rule-based, auditable alerts. No external market actions are executed."""
    frame = load_prices(source_mode=source_mode)
    if frame.empty:
        return 0
    expected_quality = "synthetic" if source_mode == "simulated" else "valid"
    frame = frame[(frame["quality_status"] == expected_quality) & (frame["base_unit"].isin(["kg", "litre", "liter", "piece", "dozen"]))]
    frame = frame[frame["price_value"].map(lambda value: math.isfinite(value) and value > 0)]
    if source_mode == "observed":
        frame = frame[~frame["is_simulated"] & (frame["source"] == "DOCA_PRICE_MONITORING")]
    elif source_mode != "simulated":
        raise ValueError("Use observed or simulated alerts explicitly")
    else:
        frame = frame[frame["is_simulated"]]
    as_of = pd.Timestamp(as_of_date or datetime.now(timezone.utc).date().isoformat())
    created = 0
    for (commodity, geography, price_type, unit, source, market_level), group in frame.groupby(
        ["commodity", "geography", "price_type", "base_unit", "source", "market_level"], dropna=False
    ):
        group = group.sort_values(["observed_date", "id"]).drop_duplicates(subset=["observed_date"], keep="last")
        if len(group) < 2:
            continue
        latest = group.iloc[-1]
        # Operational alerts are for recent, dated official observations, not archival studies.
        if not 0 <= (as_of - latest["observed_date"]).days <= 7:
            continue
        # Find a comparison observation near 30 days before the latest date.
        target = latest["observed_date"] - pd.Timedelta(days=30)
        prior = group[(group["observed_date"] <= target) & (group["observed_date"] >= target - pd.Timedelta(days=7))]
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
                   AND is_simulated=? AND created_at >= ? ORDER BY id DESC LIMIT 1""",
                (commodity, geography, code, int(bool(latest["is_simulated"])), (datetime.now(timezone.utc) - timedelta(hours=24)).isoformat()),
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
                    "source": str(source),
                    "market_level": str(market_level),
                    "base_unit": str(unit),
                }, is_simulated=bool(latest["is_simulated"]))
                _create_recommendation(alert_id, commodity, code, float(latest["price_value"]),
                                       is_simulated=bool(latest["is_simulated"]))
                created += 1
    return created


def backfill_idp_history(
    state_filter: str | None = "Telangana",
    start_date: str | None = None,
    end_date: str | None = None,
    batch_size: int = 5000,
    commodity_filter: str | None = None,
) -> dict[str, Any]:
    """Idempotently import historical DoCA state-level retail and wholesale data.

    This is an explicit one-time/backfill operation, not part of frequent live sync.
    It streams batches into SQLite to avoid loading 100+ MB resources into memory.
    """
    adapter = IndiaDataPortalSource()
    results: list[dict[str, Any]] = []
    for price_type in ("retail", "wholesale_state"):
        source_name = f"IDP_DOCA_HISTORICAL_{price_type.upper()}"
        started = utc_now()
        timer_start = time.perf_counter()
        received = 0
        saved = 0
        first_date: str | None = None
        last_date: str | None = None
        try:
            for batch in adapter.iter_batches(
                price_type=price_type, batch_size=batch_size, state_filter=state_filter,
                start_date=start_date, end_date=end_date, commodity_filter=commodity_filter,
            ):
                batch_received, batch_saved = insert_observations(batch)
                received += batch_received
                saved += batch_saved
                batch_dates = [row["observed_date"] for row in batch]
                if batch_dates:
                    first_date = min(first_date, min(batch_dates)) if first_date else min(batch_dates)
                    last_date = max(last_date, max(batch_dates)) if last_date else max(batch_dates)
                logger.info("IDP historical import %s: received=%s saved=%s", price_type, received, saved)
            duration_ms = round((time.perf_counter() - timer_start) * 1000, 2)
            status = "success" if received else "success_empty"
            adapter_stats = dict(getattr(adapter, "stats", {}) or {})
            resource_id = (
                "45f8c494-03d2-46b5-aa1a-a5e3656c3da6"
                if price_type == "retail"
                else "e6b8a69f-2701-4017-b24a-d16614c62000"
            )
            if adapter_stats.get("invalid_rows_rejected", 0):
                record_quality_issue(
                    source_name, "historical_rows_rejected", "medium", resource_id,
                    f"Importer rejected {adapter_stats['invalid_rows_rejected']:,} malformed or incomplete source rows. "
                    f"Raw rows scanned: {adapter_stats.get('raw_rows_scanned', 0):,}.",
                )
            if adapter_stats.get("unit_unverified_rows", 0):
                record_quality_issue(
                    source_name, "historical_unit_unverified", "medium", resource_id,
                    f"{adapter_stats['unit_unverified_rows']:,} imported rows have no unit mapping "
                    "and are excluded from matched price analytics.",
                )
            if adapter_stats.get("provisional_unit_mappings", 0):
                record_quality_issue(
                    source_name, "historical_unit_mapping_provisional", "medium", resource_id,
                    f"{adapter_stats['provisional_unit_mappings']:,} imported rows use a provisional "
                    "mapping from source field-level units and current DoCA commodity definitions. "
                    "Verify source-year conventions before publishing model findings.",
                )
            run_details = {
                "duration_ms": duration_ms, "state_filter": state_filter,
                "start_date_filter": start_date, "end_date_filter": end_date,
                "first_observed_date": first_date, "last_observed_date": last_date,
                "resource_id": resource_id,
                "adapter_stats": adapter_stats,
                "idempotent": True,
            }
            record_source_run(source_name, started, status, received, saved, details=run_details)
            results.append({"source": source_name, "status": status, "records_received": received,
                            "records_saved_or_updated": saved, "duration_ms": duration_ms,
                            "first_observed_date": first_date, "last_observed_date": last_date,
                            "adapter_stats": adapter_stats})
        except Exception as exc:
            duration_ms = round((time.perf_counter() - timer_start) * 1000, 2)
            logger.exception("Historical IDP import failed for %s", price_type)
            record_quality_issue(source_name, "historical_import_error", "high", source_name, str(exc))
            record_source_run(source_name, started, "failed", received, saved, str(exc),
                              details={"duration_ms": duration_ms, "state_filter": state_filter})
            results.append({"source": source_name, "status": "failed", "records_received": received,
                            "records_saved_or_updated": saved, "error": str(exc), "duration_ms": duration_ms,
                            "adapter_stats": dict(getattr(adapter, "stats", {}) or {})})
    return {"state_filter": state_filter, "date_range": {"start": start_date, "end": end_date}, "sources": results}
