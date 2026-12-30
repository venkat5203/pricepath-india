from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any

import numpy as np
import pandas as pd
from scipy.stats import t as student_t

from pricepath.db import fetch_all


@dataclass
class SeriesSummary:
    commodity: str
    geography: str
    price_type: str
    base_unit: str
    latest_date: str
    latest_price: float
    earliest_date: str
    earliest_price: float
    absolute_change: float
    percentage_change: float
    observations: int
    source: str
    is_simulated: bool

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def load_prices(
    source_mode: str = "all",
    commodity: str | None = None,
    geography: str | None = None,
    price_type: str | None = None,
    start_date: str | None = None,
) -> pd.DataFrame:
    clauses: list[str] = []
    params: list[Any] = []
    if source_mode == "observed":
        clauses.append("is_simulated = 0")
    elif source_mode == "simulated":
        clauses.append("is_simulated = 1")
    if commodity:
        clauses.append("commodity = ?")
        params.append(commodity)
    if geography:
        clauses.append("geography = ?")
        params.append(geography)
    if price_type:
        clauses.append("price_type = ?")
        params.append(price_type)
    if start_date:
        clauses.append("observed_date >= ?")
        params.append(start_date)
    where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    rows = fetch_all(
        f"""SELECT * FROM price_observations {where}
            ORDER BY observed_date, commodity, geography, price_type""",
        tuple(params),
    )
    frame = pd.DataFrame(rows)
    if not frame.empty:
        frame["observed_date"] = pd.to_datetime(frame["observed_date"], errors="coerce")
        frame["price_value"] = pd.to_numeric(frame["price_value"], errors="coerce")
        frame["is_simulated"] = frame["is_simulated"].astype(bool)
    return frame


def list_filters() -> dict[str, list[str]]:
    rows = fetch_all(
        """SELECT DISTINCT commodity, geography, price_type, source
           FROM price_observations ORDER BY commodity"""
    )
    return {
        "commodities": sorted({r["commodity"] for r in rows}),
        "geographies": sorted({r["geography"] for r in rows}),
        "price_types": sorted({r["price_type"] for r in rows}),
        "sources": sorted({r["source"] for r in rows}),
    }


def series_summaries(source_mode: str = "all") -> list[dict[str, Any]]:
    frame = load_prices(source_mode=source_mode)
    if frame.empty:
        return []
    summaries: list[dict[str, Any]] = []
    group_keys = ["commodity", "geography", "price_type", "base_unit", "source", "is_simulated"]
    for key, group in frame.groupby(group_keys, dropna=False):
        group = group.sort_values("observed_date")
        first = group.iloc[0]
        last = group.iloc[-1]
        change = float(last["price_value"] - first["price_value"])
        pct = (change / float(first["price_value"]) * 100) if float(first["price_value"]) else 0.0
        summaries.append(SeriesSummary(
            commodity=str(key[0]), geography=str(key[1]), price_type=str(key[2]),
            base_unit=str(key[3]), earliest_date=first["observed_date"].date().isoformat(),
            earliest_price=float(first["price_value"]), latest_date=last["observed_date"].date().isoformat(),
            latest_price=float(last["price_value"]), absolute_change=change, percentage_change=pct,
            observations=len(group), source=str(key[4]), is_simulated=bool(key[5]),
        ).to_dict())
    return summaries


def paired_retail_wholesale(source_mode: str = "observed", geography: str | None = None) -> pd.DataFrame:
    frame = load_prices(source_mode=source_mode, geography=geography)
    if frame.empty:
        return pd.DataFrame()
    frame = frame[frame["price_type"].isin(["retail", "wholesale"])].copy()
    # Pair only records with the same commodity, exact geography, date, base unit and source.
    # Invalid/unmapped source rows are retained for auditability but excluded from
    # price comparisons. Pair only exact product, date, geography, source, market
    # level and normalized measurement unit matches.
    if "quality_status" in frame.columns:
        allowed_quality = {"valid", "synthetic"} if source_mode in {"simulated", "all"} else {"valid"}
        frame = frame[frame["quality_status"].isin(allowed_quality)].copy()
    keys = ["commodity", "geography", "observed_date", "base_unit", "source", "market_level"]
    frame = frame.sort_values(["observed_date", "id"]).drop_duplicates(
        subset=keys + ["price_type"], keep="last"
    )
    wide = frame.pivot_table(index=keys, columns="price_type", values="price_value", aggfunc="last").reset_index()
    if "retail" not in wide.columns or "wholesale" not in wide.columns:
        return pd.DataFrame()
    wide = wide.dropna(subset=["retail", "wholesale"]).sort_values(["commodity", "geography", "observed_date"])
    wide["retail_wholesale_gap"] = wide["retail"] - wide["wholesale"]
    wide["gap_pct_of_wholesale"] = np.where(wide["wholesale"] != 0, wide["retail_wholesale_gap"] / wide["wholesale"] * 100, np.nan)
    return wide


def estimate_asymmetric_pass_through(
    commodity: str,
    geography: str,
    source_mode: str = "observed",
    minimum_pairs: int = 30,
) -> dict[str, Any]:
    paired = paired_retail_wholesale(source_mode=source_mode, geography=geography)
    if paired.empty:
        return {"status": "insufficient_data", "reason": "No same-date retail/wholesale pairs are available."}
    paired = paired[paired["commodity"] == commodity].sort_values("observed_date")
    # A regression across different source, market-level or unit series is not comparable.
    series_keys = [key for key in ("source", "base_unit", "market_level") if key in paired.columns]
    if series_keys and len(paired[series_keys].drop_duplicates()) > 1:
        return {"status": "insufficient_data", "reason": "Multiple incompatible price series match. Select one comparable source and unit."}
    # The model below is an exploratory contemporaneous short-run regression, not a causal NARDL model.
    paired = paired.drop_duplicates(subset=["observed_date"])
    if len(paired) < minimum_pairs:
        return {
            "status": "insufficient_data",
            "reason": f"Only {len(paired)} matched observations are available; at least {minimum_pairs} are required for this exploratory regression.",
            "matched_observations": int(len(paired)),
            "minimum_required": minimum_pairs,
            "model": "Exploratory short-run asymmetric pass-through OLS",
        }
    paired = paired.sort_values("observed_date").copy()
    paired["d_retail"] = paired["retail"].diff()
    paired["d_wholesale"] = paired["wholesale"].diff()
    paired = paired.dropna(subset=["d_retail", "d_wholesale"])
    paired["wholesale_up"] = paired["d_wholesale"].clip(lower=0)
    paired["wholesale_down"] = paired["d_wholesale"].clip(upper=0)
    y = paired["d_retail"].to_numpy(dtype=float)
    x = np.column_stack([
        np.ones(len(paired)),
        paired["wholesale_up"].to_numpy(dtype=float),
        paired["wholesale_down"].to_numpy(dtype=float),
    ])
    beta, *_ = np.linalg.lstsq(x, y, rcond=None)
    predicted = x @ beta
    residual = y - predicted
    ss_res = float(np.sum(residual ** 2))
    ss_tot = float(np.sum((y - y.mean()) ** 2))
    r_squared = 1 - ss_res / ss_tot if ss_tot else 0.0
    degrees_freedom = max(len(y) - x.shape[1], 1)
    sigma_squared = ss_res / degrees_freedom
    covariance = sigma_squared * np.linalg.pinv(x.T @ x)
    standard_errors = np.sqrt(np.maximum(np.diag(covariance), 0))
    t_statistics = np.divide(beta, standard_errors, out=np.zeros_like(beta), where=standard_errors > 0)
    p_values = 2 * student_t.sf(np.abs(t_statistics), df=degrees_freedom)
    beta_up, beta_down = float(beta[1]), float(beta[2])
    return {
        "status": "exploratory_result",
        "commodity": commodity,
        "geography": geography,
        "matched_observations": int(len(paired)),
        "beta_up": beta_up,
        "beta_down": beta_down,
        "asymmetry_gap": beta_up - beta_down,
        "beta_up_standard_error": float(standard_errors[1]),
        "beta_down_standard_error": float(standard_errors[2]),
        "beta_up_p_value": float(p_values[1]),
        "beta_down_p_value": float(p_values[2]),
        "r_squared": float(r_squared),
        "interpretation": (
            "The estimated retail response differs between wholesale increases and decreases. "
            "This is exploratory association, not proof of causation."
            if abs(beta_up - beta_down) > 0.10 else
            "This sample does not show a large difference in the estimated short-run responses."
        ),
        "limitations": [
            "Requires truly comparable same-market, same-product, same-unit time series.",
            "This short-run OLS is not a complete asymmetric error-correction/NARDL model.",
            "Seasonality, inventory, quality, taxes, freight, market power and demand can confound the relationship.",
        ],
        "model": "Exploratory short-run asymmetric pass-through OLS",
    }


def price_spread_summary(source_mode: str = "observed") -> list[dict[str, Any]]:
    paired = paired_retail_wholesale(source_mode=source_mode)
    if paired.empty:
        return []
    latest = paired.sort_values("observed_date").groupby(["commodity", "geography", "base_unit"]).tail(1)
    return latest[["commodity", "geography", "base_unit", "observed_date", "retail", "wholesale", "retail_wholesale_gap", "gap_pct_of_wholesale"]].to_dict(orient="records")


def household_basket_impact(
    quantities: dict[str, float],
    geography: str,
    source_mode: str = "observed",
    comparison_days: int = 30,
    as_of_date: str | None = None,
) -> dict[str, Any]:
    """Price a user-defined basket without mixing stale or unlike observations.

    Current totals include only items with a recent positive retail observation.
    The period change includes only items with a sufficiently close historical
    observation from the same source, market level and unit.
    """
    frame = load_prices(source_mode=source_mode, geography=geography, price_type="retail")
    if frame.empty:
        return {"status": "no_data", "message": "No retail price observations are available for this geography and source filter."}

    frame = frame.copy()
    frame["observed_date"] = pd.to_datetime(frame["observed_date"], errors="coerce")
    frame["price_value"] = pd.to_numeric(frame["price_value"], errors="coerce")
    frame = frame.dropna(subset=["observed_date", "price_value"])
    frame = frame[(frame["price_value"] > 0) & np.isfinite(frame["price_value"])]
    frame = frame[frame["base_unit"].isin(["kg", "litre", "dozen"])]
    if "quality_status" in frame.columns:
        allowed = ["valid"] if source_mode == "observed" else ["valid", "synthetic"]
        frame = frame[frame["quality_status"].isin(allowed)]
    if as_of_date:
        reference = pd.Timestamp(as_of_date)
        frame = frame[frame["observed_date"] <= reference]
        if source_mode == "observed":
            # Public basket deliberately restricts the benchmark to the verified national series.
            frame = frame[(frame["source"] == "DOCA_PRICE_MONITORING") & (frame["market_level"] == "national_average")]
        if frame.empty or (reference - frame["observed_date"].max()).days > 7:
            return {"status": "no_data", "message": "No current comparable retail reports within seven days."}
    if frame.empty:
        return {"status": "no_data", "message": "The available retail observations did not contain valid positive prices."}

    latest_dataset_date = frame["observed_date"].max()
    target_date = latest_dataset_date - pd.Timedelta(comparison_days, unit="D")
    max_current_age_days = 7
    baseline_tolerance_days = max(3, min(7, round(comparison_days * 0.2)))
    result_rows: list[dict[str, Any]] = []
    unavailable: list[dict[str, str]] = []
    current_total = 0.0
    comparable_current_total = 0.0
    comparison_total = 0.0
    compared_count = 0

    for commodity, raw_quantity in quantities.items():
        label = str(commodity).strip()
        try:
            quantity = float(raw_quantity)
        except (TypeError, ValueError):
            quantity = 0.0
        if not label or not np.isfinite(quantity) or quantity <= 0:
            unavailable.append({"commodity": label or "Unknown item", "reason": "Enter a quantity greater than zero."})
            continue

        subset = frame[frame["commodity"].astype(str).str.casefold() == label.casefold()]
        if subset.empty:
            unavailable.append({"commodity": label, "reason": "No matching national retail observation is available."})
            continue

        subset = subset.sort_values("observed_date")
        latest_row = subset.iloc[-1]
        current_date = latest_row["observed_date"]
        freshness_reference = pd.Timestamp(as_of_date) if as_of_date else latest_dataset_date
        current_age_days = max(0, int((freshness_reference - current_date).days))
        if current_age_days > max_current_age_days:
            unavailable.append({
                "commodity": label,
                "reason": f"The latest observation is {current_age_days} days older than the newest report; it is not used in the current total.",
            })
            continue

        base_unit = str(latest_row.get("base_unit") or "").strip()
        series = subset[subset["base_unit"].astype(str) == base_unit]
        source = latest_row.get("source")
        if "source" in series.columns and source is not None:
            series = series[series["source"] == source]
        market_level = latest_row.get("market_level")
        if "market_level" in series.columns and market_level is not None:
            series = series[series["market_level"] == market_level]
        series = series.sort_values("observed_date")
        current = series.iloc[-1]
        current_price = float(current["price_value"])
        current_cost = current_price * quantity
        current_total += current_cost

        prior_target = current["observed_date"] - pd.Timedelta(comparison_days, unit="D")
        prior_rows = series[series["observed_date"] <= prior_target]
        prior = prior_rows.iloc[-1] if not prior_rows.empty else None
        comparison_price = None
        comparison_cost = None
        comparison_date = None
        difference = None
        change_pct = None
        if prior is not None:
            baseline_gap_days = int((prior_target - prior["observed_date"]).days)
            if 0 <= baseline_gap_days <= baseline_tolerance_days:
                comparison_price = float(prior["price_value"])
                comparison_cost = comparison_price * quantity
                comparison_date = prior["observed_date"].date().isoformat()
                difference = current_cost - comparison_cost
                change_pct = ((current_price - comparison_price) / comparison_price * 100) if comparison_price else None
                comparable_current_total += current_cost
                comparison_total += comparison_cost
                compared_count += 1

        result_rows.append({
            "commodity": label,
            "quantity": quantity,
            "base_unit": base_unit,
            "source": str(source or ""),
            "market_level": str(market_level or ""),
            "current_unit_price": current_price,
            "comparison_unit_price": comparison_price,
            "current_observation_date": current["observed_date"].date().isoformat(),
            "comparison_observation_date": comparison_date,
            "current_age_days": current_age_days,
            "current_cost": current_cost,
            "comparison_cost": comparison_cost,
            "difference": difference,
            "change_pct": change_pct,
        })
        if comparison_price is None:
            unavailable.append({"commodity": label, "reason": "A close matching observation from the comparison period is not available; this item is excluded from the change calculation."})

    if not result_rows:
        return {
            "status": "no_data",
            "message": "None of the selected basket products have a recent matching retail observation.",
            "missing_commodities": [item["commodity"] for item in unavailable],
            "unavailable_items": unavailable,
        }

    selected_count = len(quantities)
    priced_count = len(result_rows)
    delta = comparable_current_total - comparison_total if compared_count else None
    delta_pct = (delta / comparison_total * 100) if compared_count and comparison_total else None
    return {
        "status": "ok",
        "geography": geography,
        "latest_observation_date": latest_dataset_date.date().isoformat(),
        "comparison_target_date": target_date.date().isoformat(),
        "comparison_days": comparison_days,
        "selected_items": selected_count,
        "priced_items": priced_count,
        "compared_items": compared_count,
        "comparison_coverage_pct": round(compared_count / selected_count * 100, 1) if selected_count else 0.0,
        "comparison_complete": compared_count == selected_count and not unavailable,
        "current_basket_cost": round(current_total, 2),
        "current_comparable_basket_cost": round(comparable_current_total, 2) if compared_count else None,
        "comparison_basket_cost": round(comparison_total, 2) if compared_count else None,
        "additional_cost": round(delta, 2) if delta is not None else None,
        "additional_cost_pct": round(delta_pct, 2) if delta_pct is not None else None,
        "line_items": result_rows,
        "missing_commodities": [item["commodity"] for item in unavailable],
        "unavailable_items": unavailable,
        "caveat": "This uses India national reported retail averages and your entered quantities. It is an illustrative basket, not a representative household CPI basket or a local shop quotation. The change is calculated only for items with a close, like-for-like historical observation.",
    }
