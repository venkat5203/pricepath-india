from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import pandas as pd

from pricepath.db import fetch_all
from pricepath.services.analytics import paired_retail_wholesale


def export_powerbi_csv(output_dir: str | Path = "./exports", include_simulated: bool = False) -> dict[str, Any]:
    """Export clean analytical tables for Power BI, Excel or further research."""
    destination = Path(output_dir).expanduser().resolve()
    destination.mkdir(parents=True, exist_ok=True)
    source_mode = "all" if include_simulated else "observed"
    manifest: dict[str, Any] = {
        "project": "PRICEPATH India / RATEORA",
        "exported_at_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "data_mode": source_mode.upper(),
        "simulated_data_included": bool(include_simulated),
        "tables": {},
        "important_notes": [
            "Import only OBSERVED exports for empirical research and recruiter-facing case studies.",
            "Synthetic rows are excluded by default; when included, is_simulated and source fields remain present.",
            "A matched retail-wholesale gap is not a retailer profit or margin measure.",
            "Only valid, unit-mapped observations enter matched price pairs.",
        ],
    }

    simulation_filter = "" if include_simulated else " WHERE is_simulated=0"
    price_rows = fetch_all(
        f"SELECT * FROM price_observations{simulation_filter} ORDER BY observed_date, commodity, geography, price_type"
    )
    arrivals_rows = fetch_all(
        f"SELECT * FROM market_arrivals{simulation_filter} ORDER BY observed_date, commodity, geography"
    )
    run_rows = fetch_all("SELECT * FROM source_runs ORDER BY started_at")
    issue_rows = fetch_all("SELECT * FROM data_quality_issues ORDER BY detected_at")
    alert_rows = fetch_all(
        f"SELECT * FROM alerts{simulation_filter} ORDER BY created_at"
    )
    action_rows = fetch_all(
        f"SELECT * FROM actions{simulation_filter} ORDER BY created_at"
    )

    tables: dict[str, list[dict[str, Any]]] = {
        "price_observations": price_rows,
        "market_arrivals": arrivals_rows,
        "source_runs": run_rows,
        "data_quality_issues": issue_rows,
        "alerts": alert_rows,
        "actions": action_rows,
    }
    for table_name, rows in tables.items():
        frame = pd.DataFrame(rows)
        path = destination / f"{table_name}.csv"
        frame.to_csv(path, index=False, encoding="utf-8-sig")
        manifest["tables"][table_name] = {"file": path.name, "rows": len(frame)}

    matched = paired_retail_wholesale(source_mode=source_mode)
    if not matched.empty:
        matched = matched.copy()
        matched["observed_date"] = pd.to_datetime(matched["observed_date"]).dt.strftime("%Y-%m-%d")
    matched_path = destination / "matched_retail_wholesale.csv"
    matched.to_csv(matched_path, index=False, encoding="utf-8-sig")
    manifest["tables"]["matched_retail_wholesale"] = {"file": matched_path.name, "rows": len(matched)}

    monthly = pd.DataFrame()
    if not matched.empty:
        month_work = matched.copy()
        month_work["month"] = pd.to_datetime(month_work["observed_date"]).dt.to_period("M").astype(str)
        monthly = month_work.groupby(
            ["commodity", "geography", "source", "market_level", "base_unit", "month"],
            as_index=False,
        ).agg(
            retail_price=("retail", "mean"),
            wholesale_price=("wholesale", "mean"),
            matched_days=("observed_date", "nunique"),
        )
        monthly["retail_wholesale_gap"] = monthly["retail_price"] - monthly["wholesale_price"]
        monthly["gap_pct_of_wholesale"] = monthly["retail_wholesale_gap"] / monthly["wholesale_price"] * 100
    monthly_path = destination / "monthly_matched_prices.csv"
    monthly.to_csv(monthly_path, index=False, encoding="utf-8-sig")
    manifest["tables"]["monthly_matched_prices"] = {"file": monthly_path.name, "rows": len(monthly)}

    manifest_path = destination / "export_manifest.json"
    manifest["manifest_file"] = manifest_path.name
    manifest_path.write_text(json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8")
    return manifest
