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
    keys = ["commodity", "geography", "observed_date", "base_unit", "source"]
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
) -> dict[str, Any]:
    frame = load_prices(source_mode=source_mode, geography=geography, price_type="retail")
    if frame.empty:
        return {"status": "no_data", "message": "No retail price observations are available for this geography and source filter."}
    latest_date = frame["observed_date"].max()
    current_cutoff = latest_date - pd.Timedelta(days=7)
    prior_target = latest_date - pd.Timedelta(days=comparison_days)
    result_rows = []
    current_total = 0.0
    prior_total = 0.0
    missing: list[str] = []
    for commodity, quantity in quantities.items():
        subset = frame[frame["commodity"].str.casefold() == commodity.casefold()].sort_values("observed_date")
        if subset.empty:
            missing.append(commodity)
            continue
        current_rows = subset[subset["observed_date"] >= current_cutoff]
        prior_rows = subset[subset["observed_date"] <= prior_target]
        current_price = float(current_rows.iloc[-1]["price_value"] if not current_rows.empty else subset.iloc[-1]["price_value"])
        prior_price = float(prior_rows.iloc[-1]["price_value"] if not prior_rows.empty else subset.iloc[0]["price_value"])
        current_cost = current_price * float(quantity)
        prior_cost = prior_price * float(quantity)
        current_total += current_cost
        prior_total += prior_cost
        result_rows.append({
            "commodity": commodity, "quantity": float(quantity), "base_unit": str(subset.iloc[-1]["base_unit"]),
            "current_unit_price": current_price, "comparison_unit_price": prior_price,
            "current_observation_date": current_rows.iloc[-1]["observed_date"].date().isoformat() if not current_rows.empty else subset.iloc[-1]["observed_date"].date().isoformat(),
            "comparison_observation_date": prior_rows.iloc[-1]["observed_date"].date().isoformat() if not prior_rows.empty else subset.iloc[0]["observed_date"].date().isoformat(),
            "current_cost": current_cost, "comparison_cost": prior_cost,
            "difference": current_cost - prior_cost,
        })
    if not result_rows:
        return {"status": "no_data", "message": "None of the selected basket products have matching price observations."}
    return {
        "status": "ok", "geography": geography,
        "latest_observation_date": latest_date.date().isoformat(),
        "comparison_target_date": prior_target.date().isoformat(),
        "comparison_days": comparison_days,
        "current_basket_cost": current_total,
        "comparison_basket_cost": prior_total,
        "additional_cost": current_total - prior_total,
        "additional_cost_pct": ((current_total - prior_total) / prior_total * 100) if prior_total else 0.0,
        "line_items": result_rows,
        "missing_commodities": missing,
        "caveat": "Illustrative basket from user-entered quantities; not a representative household CPI basket.",
    }
