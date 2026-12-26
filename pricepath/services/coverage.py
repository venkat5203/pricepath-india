from __future__ import annotations

from collections import defaultdict
from datetime import date
from typing import Any

import pandas as pd

from pricepath.db import fetch_all
from pricepath.services.analytics import paired_retail_wholesale


def source_coverage_report() -> dict[str, Any]:
    """Summarize coverage and freshness without blending different source grains."""
    price_rows = fetch_all(
        """SELECT source, market_level, is_simulated,
                  COUNT(*) AS observations,
                  COUNT(DISTINCT commodity) AS commodities,
                  COUNT(DISTINCT geography) AS geographies,
                  COUNT(DISTINCT price_type) AS price_types,
                  MIN(observed_date) AS first_observed_date,
                  MAX(observed_date) AS latest_observed_date,
                  MAX(retrieved_at) AS last_retrieved_at
           FROM price_observations
           GROUP BY source, market_level, is_simulated
           ORDER BY source, market_level"""
    )
    arrival_rows = fetch_all(
        """SELECT source, market_level, is_simulated, source_unit,
                  COUNT(*) AS observations,
                  COUNT(DISTINCT commodity) AS commodities,
                  COUNT(DISTINCT geography) AS geographies,
                  MIN(observed_date) AS first_observed_date,
                  MAX(observed_date) AS latest_observed_date,
                  MAX(retrieved_at) AS last_retrieved_at
           FROM market_arrivals
           GROUP BY source, market_level, is_simulated, source_unit
           ORDER BY source, market_level"""
    )
    today = date.today()
    for row in price_rows + arrival_rows:
        try:
            latest = date.fromisoformat(str(row["latest_observed_date"]))
            row["observation_age_days"] = (today - latest).days
        except (TypeError, ValueError):
            row["observation_age_days"] = None
        row["data_mode"] = "SIMULATED" if row.get("is_simulated") else "OBSERVED"
    return {
        "price_series": price_rows,
        "arrival_series": arrival_rows,
        "notes": [
            "Observation freshness is measured from the latest source observation, not the retrieval timestamp.",
            "DoCA summary pages provide national averages and a small set of comparison dates; they are not a continuous daily panel.",
            "CEDA/AGMARKNET mandi prices are wholesale market observations and are not retail prices.",
            "Arrival quantities remain in the source-reported unit. No conversion is applied unless the unit is explicitly known.",
            "Observed public records and synthetic simulator records are summarized separately.",
        ],
    }


def matchability_report(minimum_pairs: int = 30) -> dict[str, Any]:
    """Show exactly which retail/wholesale series can be paired for analysis."""
    paired = paired_retail_wholesale(source_mode="observed")
    groups: list[dict[str, Any]] = []
    if not paired.empty:
        for keys, group in paired.groupby(["commodity", "geography", "base_unit", "source", "market_level"], dropna=False):
            group = group.sort_values("observed_date")
            count = int(len(group))
            groups.append({
                "commodity": str(keys[0]),
                "geography": str(keys[1]),
                "base_unit": str(keys[2]),
                "source": str(keys[3]),
                "market_level": str(keys[4]),
                "matched_dates": count,
                "first_matched_date": group["observed_date"].min().date().isoformat(),
                "last_matched_date": group["observed_date"].max().date().isoformat(),
                "sufficient_for_exploratory_model": count >= minimum_pairs,
                "matching_rule": "Exact commodity + geography + date + base unit + source + market level",
            })
    groups.sort(key=lambda x: (-x["matched_dates"], x["commodity"], x["geography"]))

    counts = fetch_all(
        """SELECT price_type, market_level, COUNT(*) AS observations,
                  COUNT(DISTINCT commodity) AS commodities,
                  COUNT(DISTINCT geography) AS geographies
           FROM price_observations WHERE is_simulated=0
           GROUP BY price_type, market_level ORDER BY price_type, market_level"""
    )
    return {
        "status": "ok",
        "minimum_pairs_for_exploratory_model": minimum_pairs,
        "matched_series": groups,
        "source_grain_counts": counts,
        "limitations": [
            "DoCA retail and wholesale are same-source national average snapshots, not market-level daily records.",
            "CEDA mandi modal prices are a separate upstream market series and cannot be joined to a national retail average as if geography were identical.",
            "A retail-wholesale gap is not retailer profit; it includes differences in quality, logistics, handling, storage, taxes and timing.",
            "A matched series with 30 observations is only eligible for exploratory analysis, not automatically suitable for causal inference.",
        ],
    }


def arrivals_report(commodity: str | None = None, geography: str | None = None,
                    limit: int = 1000) -> list[dict[str, Any]]:
    clauses = ["is_simulated=0"]
    params: list[Any] = []
    if commodity:
        clauses.append("commodity=?")
        params.append(commodity)
    if geography:
        clauses.append("geography=?")
        params.append(geography)
    params.append(min(max(limit, 1), 10000))
    return fetch_all(
        f"""SELECT id, source, source_record_id, observed_date, commodity, geography,
                   quantity_value, source_unit, market_level, retrieved_at, metadata_json
            FROM market_arrivals WHERE {' AND '.join(clauses)}
            ORDER BY observed_date DESC LIMIT ?""",
        tuple(params),
    )


def public_source_health() -> dict[str, Any]:
    """Public freshness summary, excluding synthetic records and internal exception text."""
    report = source_coverage_report()
    rows = []
    for kind, series in (("price", report["price_series"]), ("arrivals", report["arrival_series"])):
        for row in series:
            if row.get("is_simulated"):
                continue
            source = str(row["source"])
            age = row.get("observation_age_days")
            if "HISTORICAL" in source:
                status, threshold = "historical_archive", None
            else:
                threshold = 3 if source.startswith("DOCA") else 35 if "CEDA" in source else 7
                status = "unknown" if age is None or age < 0 else "current" if age <= threshold else "stale"
            rows.append({"kind": kind, "source": source, "market_level": row["market_level"],
                         "latest_observed_date": row["latest_observed_date"],
                         "last_retrieved_at": row["last_retrieved_at"],
                         "observation_age_days": age, "freshness_threshold_days": threshold,
                         "status": status, "observations": int(row["observations"])})
    return {"status": "ok" if rows else "unavailable", "series": rows,
            "note": "Freshness is a source-cadence indicator, not a guarantee for every item or market. Historical archives are never presented as current prices."}
