from __future__ import annotations

from typing import Any
import numpy as np
import pandas as pd
import statsmodels.api as sm

from pricepath.services.econometrics import build_monthly_matched_panel, estimate_nardl


def _number(v):
    v = float(v)
    return v if np.isfinite(v) else None


def fixed_break_test(panel: pd.DataFrame, break_month: str) -> dict[str, Any]:
    """Exploratory fixed-date Chow-style interaction Wald test on monthly log changes."""
    try:
        cutoff = pd.Period(break_month, freq="M")
        months = pd.PeriodIndex(panel["month"], freq="M")
    except (ValueError, TypeError):
        return {"status": "invalid_break_month"}
    frame = pd.DataFrame({
        "retail": np.log(panel["retail"].astype(float)).diff().to_numpy(),
        "wholesale": np.log(panel["wholesale"].astype(float)).diff().to_numpy(),
        "post": (months >= cutoff).astype(float),
    }).dropna()
    before, after = int((frame.post == 0).sum()), int((frame.post == 1).sum())
    if min(before, after) < 24:
        return {"status": "insufficient_segments", "break_month": str(cutoff),
                "before": before, "after": after, "minimum_each": 24}
    frame["interaction"] = frame.wholesale * frame.post
    x = sm.add_constant(frame[["wholesale", "post", "interaction"]])
    if np.linalg.matrix_rank(x) < x.shape[1]:
        return {"status": "rank_deficient"}
    fit = sm.OLS(frame.retail, x).fit(cov_type="HAC", cov_kwds={"maxlags": 3})
    test = fit.wald_test(np.array([[0, 0, 1, 0], [0, 0, 0, 1]]), scalar=True)
    return {"status": "exploratory_result", "break_month": str(cutoff),
            "before": before, "after": after, "joint_wald_statistic": _number(test.statistic),
            "joint_pvalue": _number(test.pvalue),
            "pre_wholesale_coefficient": _number(fit.params["wholesale"]),
            "post_wholesale_coefficient": _number(fit.params["wholesale"] + fit.params["interaction"]),
            "note": "Fixed-date change-regression test, not a structural-break test of NARDL cointegration or a causal attribution."}


def walk_forward_backtest(panel: pd.DataFrame, train_months: int = 60) -> dict[str, Any]:
    """One-step price benchmark: each model only uses data available before the target month."""
    if len(panel) < train_months + 12:
        return {"status": "insufficient_data", "minimum_months": train_months + 12}
    prices = panel.retail.astype(float).to_numpy()
    wholesale = panel.wholesale.astype(float).to_numpy()
    months = panel.month.astype(str).to_list()
    log_r, log_w = np.log(prices), np.log(wholesale)
    records = []
    for t in range(train_months, len(panel)):
        # Training rows predict r[i] from r[i-1] and w[i-1]. No target-month wholesale input.
        x = np.column_stack([np.ones(t-1), log_r[:t-1], log_w[:t-1]])
        y = log_r[1:t]
        coef = np.linalg.lstsq(x, y, rcond=None)[0]
        estimate = float(np.exp(np.array([1, log_r[t-1], log_w[t-1]]) @ coef))
        if not np.isfinite(estimate):
            return {"status": "model_error", "reason": "Non-finite prediction"}
        records.append({"month": months[t], "trained_through": months[t-1], "observed": float(prices[t]),
                        "lagged_model": estimate, "naive_last_month": float(prices[t-1])})
    def metrics(field):
        actual = np.array([r["observed"] for r in records])
        error = np.array([r[field] for r in records]) - actual
        return {"mae_rupees_per_unit": float(np.mean(np.abs(error))),
                "rmse_rupees_per_unit": float(np.sqrt(np.mean(error ** 2))),
                "mape_pct": float(np.mean(np.abs(error)/actual)*100)}
    return {"status": "backtest_result", "training_months_minimum": train_months,
            "test_months": len(records), "lagged_model": metrics("lagged_model"),
            "naive_last_month": metrics("naive_last_month"), "predictions": records,
            "note": "Historical expanding-window benchmark, not a deployed forecast. Only prior-month observed data enters the prediction; publication lags and revisions are not reconstructed."}


def research_robustness(commodity: str, geography: str, start_month: str, end_month: str,
                        break_month: str | None = None) -> dict[str, Any]:
    panel, meta = build_monthly_matched_panel(commodity, geography, "observed", start_month, end_month)
    if panel.empty or not meta.get("monthly_continuity") or len(panel) < 60:
        return {"status": "insufficient_data", "panel": meta,
                "reason": "60+ continuous matched months are required"}
    variants = [(start_month, end_month, 1, "lag ceiling 1"),
                (start_month, end_month, 3, "baseline lag ceiling 3"),
                (start_month, end_month, 4, "lag ceiling 4")]
    if len(panel) >= 72:
        variants += [(str(pd.Period(start_month, "M") + 12), end_month, 3, "trim first 12 months"),
                     (start_month, str(pd.Period(end_month, "M") - 12), 3, "trim last 12 months")]
    sensitivity = []
    for start, end, lag, name in variants:
        model = estimate_nardl(commodity, geography, maximum_lag=lag, start_month=start, end_month=end)
        lr = model.get("long_run", {})
        sensitivity.append({"specification": name, "start_month": start, "end_month": end, "maximum_lag": lag,
                            "status": model.get("status"), "selected_lags": model.get("selected_lags"),
                            "long_run_up": lr.get("long_run_up"), "long_run_down": lr.get("long_run_down"),
                            "symmetry_pvalue": lr.get("symmetry_wald_test", {}).get("pvalue"),
                            "interpretable": lr.get("interpretable", False),
                            "bounds_status": model.get("bounds_test", {}).get("status"),
                            "asymmetry_detected": model.get("asymmetry_detected")})
    return {"status": "ok", "commodity": commodity, "geography": geography, "panel": meta,
            "sensitivity": sensitivity, "backtest": walk_forward_backtest(panel),
            "fixed_break": fixed_break_test(panel, break_month) if break_month else {"status": "not_requested"},
            "note": "Sensitivity variants are declared in advance; no result is selected for statistical significance."}
