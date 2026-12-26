from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import warnings
import re

import numpy as np
import pandas as pd
from statsmodels.stats.diagnostic import acorr_ljungbox, het_arch
from statsmodels.tsa.stattools import adfuller, kpss
from statsmodels.tsa.ardl import UECM
from statsmodels.tools.sm_exceptions import InterpolationWarning

from pricepath.services.analytics import paired_retail_wholesale


@dataclass
class IntegrationDiagnostics:
    variable: str
    adf_level_pvalue: float | None
    kpss_level_pvalue: float | None
    adf_first_difference_pvalue: float | None
    kpss_first_difference_pvalue: float | None
    likely_order: str
    i2_warning: bool

    def to_dict(self) -> dict[str, Any]:
        return self.__dict__.copy()


def _safe_pvalue(value: float) -> float | None:
    if value is None or not np.isfinite(value):
        return None
    return float(value)


def _stationarity_test(series: pd.Series) -> tuple[float | None, float | None]:
    clean = pd.to_numeric(series, errors="coerce").dropna().astype(float)
    if len(clean) < 15 or clean.nunique() < 3:
        return None, None
    try:
        adf_p = float(adfuller(clean, regression="c", autolag="AIC")[1])
    except (ValueError, np.linalg.LinAlgError):
        adf_p = None
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", InterpolationWarning)
            kpss_p = float(kpss(clean, regression="c", nlags="auto")[1])
    except (ValueError, np.linalg.LinAlgError):
        kpss_p = None
    return _safe_pvalue(adf_p), _safe_pvalue(kpss_p)


def integration_diagnostic(series: pd.Series, name: str) -> IntegrationDiagnostics:
    level_adf, level_kpss = _stationarity_test(series)
    diff = series.diff().dropna()
    diff_adf, diff_kpss = _stationarity_test(diff)

    # ADF H0: unit root; KPSS H0: stationarity. We only flag possible I(2)
    # when both tests point to a non-stationary first difference.
    level_stationary = level_adf is not None and level_adf < 0.05 and level_kpss is not None and level_kpss >= 0.05
    diff_stationary = diff_adf is not None and diff_adf < 0.05 and diff_kpss is not None and diff_kpss >= 0.05
    i2_warning = diff_adf is not None and diff_adf >= 0.05 and diff_kpss is not None and diff_kpss < 0.05
    if level_stationary:
        order = "I(0)-like"
    elif diff_stationary:
        order = "I(1)-like"
    elif i2_warning:
        order = "possible I(2) — standard ARDL bounds approach not suitable"
    else:
        order = "inconclusive — inspect plots and test specification"
    return IntegrationDiagnostics(
        variable=name,
        adf_level_pvalue=level_adf,
        kpss_level_pvalue=level_kpss,
        adf_first_difference_pvalue=diff_adf,
        kpss_first_difference_pvalue=diff_kpss,
        likely_order=order,
        i2_warning=i2_warning,
    )


def build_monthly_matched_panel(
    commodity: str,
    geography: str,
    source_mode: str = "observed",
    start_month: str | None = None,
    end_month: str | None = None,
) -> tuple[pd.DataFrame, dict[str, Any]]:
    """Build monthly mean prices only after exact daily retail/wholesale matching.

    Source, exact geography, commodity, observation date, market level and normalized
    base unit must match. A missing calendar month is not dropped/interpolated: lag
    models require an equally spaced monthly series.
    """
    paired = paired_retail_wholesale(source_mode=source_mode, geography=geography)
    if paired.empty:
        return pd.DataFrame(), {"reason": "No exact same-date retail/wholesale pairs are available."}
    paired = paired[paired["commodity"].str.casefold() == commodity.casefold()].copy()
    if paired.empty:
        return pd.DataFrame(), {"reason": "No exact paired observations for this commodity and geography."}

    paired["observed_date"] = pd.to_datetime(paired["observed_date"], errors="coerce")
    paired = paired.dropna(subset=["observed_date"]).sort_values("observed_date")
    try:
        for value in (start_month, end_month):
            if value and not re.fullmatch(r"(?:19|20)[0-9]{2}-(?:0[1-9]|1[0-2])", value):
                raise ValueError("Expected YYYY-MM")
        selected_start = pd.Period(start_month, freq="M") if start_month else None
        selected_end = pd.Period(end_month, freq="M") if end_month else None
        if selected_start and selected_end and selected_start > selected_end:
            raise ValueError("Start must precede end")
    except (ValueError, TypeError):
        return pd.DataFrame(), {"reason": "Invalid analysis month range. Use YYYY-MM."}
    periods = paired["observed_date"].dt.to_period("M")
    if selected_start:
        paired = paired[periods >= selected_start]
    if selected_end:
        paired = paired[paired["observed_date"].dt.to_period("M") <= selected_end]
    if paired.empty:
        return pd.DataFrame(), {"reason": "No matched observations in the selected month range."}
    series_keys = ["source", "market_level", "base_unit"]
    distinct = paired[series_keys].drop_duplicates()
    if len(distinct) != 1:
        return pd.DataFrame(), {
            "reason": "Multiple source, unit or market-level series match; use a single comparable series.",
            "candidate_series": distinct.to_dict("records"),
        }
    paired["month"] = paired["observed_date"].dt.to_period("M")
    monthly = paired.groupby("month", observed=True).agg(
        retail=("retail", "mean"), wholesale=("wholesale", "mean"),
        matched_days=("observed_date", "nunique"),
    ).reset_index()
    if monthly.empty:
        return pd.DataFrame(), {"reason": "No monthly observations after exact matching."}

    expected_months = pd.period_range(selected_start or monthly["month"].min(), selected_end or monthly["month"].max(), freq="M")
    observed_months = pd.PeriodIndex(monthly["month"], freq="M")
    missing = expected_months.difference(observed_months)
    uses_provisional_unit_map = bool((paired["source"] == "IDP_DOCA_HISTORICAL").any())
    details = {
        "commodity": commodity,
        "geography": geography,
        "unit_mapping_status": (
            "provisional_source_field_mapping; source-year unit convention not independently verified"
            if uses_provisional_unit_map else "source-reported units or non-IDP mapping; inspect provenance"
        ),
        "unit_mapping_warning": (
            "Historical DoCA has no unit column per row; conversion uses source price field metadata and the DoCA commodity-unit "
            "definition and must be checked against source-year conventions before publication."
            if uses_provisional_unit_map else None
        ),
        "matched_daily_observations": int(len(paired)),
        "monthly_observations": int(len(monthly)),
        "start_month": str(expected_months.min()),
        "end_month": str(expected_months.max()),
        "missing_months": [str(x) for x in missing],
        "monthly_continuity": len(missing) == 0,
    }
    if len(missing):
        details["reason"] = (
            f"The monthly panel has {len(missing)} missing calendar month(s). "
            "The model will not compress time or silently interpolate missing prices."
        )
        return monthly, details

    monthly["month"] = monthly["month"].astype(str)
    monthly["retail"] = pd.to_numeric(monthly["retail"], errors="coerce")
    monthly["wholesale"] = pd.to_numeric(monthly["wholesale"], errors="coerce")
    if (monthly[["retail", "wholesale"]] <= 0).any().any():
        details["reason"] = "Non-positive matched prices exist; log-price model is not appropriate."
        return monthly, details
    return monthly, details


def _wald_test(result, restriction: dict[str, float]) -> dict[str, float | None]:
    names = list(result.model.exog_names)
    row = np.zeros(len(names), dtype=float)
    for name, weight in restriction.items():
        if name not in names:
            return {"statistic": None, "pvalue": None, "df_num": None}
        row[names.index(name)] = float(weight)
    try:
        test = result.wald_test(row.reshape(1, -1), scalar=True)
        return {
            "statistic": float(np.asarray(test.statistic).squeeze()),
            "pvalue": float(np.asarray(test.pvalue).squeeze()),
            "df_num": float(getattr(test, "df_num", 1)),
        }
    except Exception:
        return {"statistic": None, "pvalue": None, "df_num": None}


def _long_run_gap_with_ci(result, rho_name: str, pos_name: str, neg_name: str) -> dict[str, float | None]:
    names = list(result.model.exog_names)
    params = np.asarray(result.params, dtype=float)
    covariance = np.asarray(result.cov_params(), dtype=float)
    idx = {name: names.index(name) for name in (rho_name, pos_name, neg_name) if name in names}
    if len(idx) != 3:
        return {"long_run_up": None, "long_run_down": None, "long_run_gap": None,
                "long_run_gap_se": None, "long_run_gap_ci_low": None, "long_run_gap_ci_high": None}
    rho = params[idx[rho_name]]
    theta_pos = params[idx[pos_name]]
    theta_neg = params[idx[neg_name]]
    if abs(rho) < 1e-8:
        return {"long_run_up": None, "long_run_down": None, "long_run_gap": None,
                "long_run_gap_se": None, "long_run_gap_ci_low": None, "long_run_gap_ci_high": None}
    long_up = -theta_pos / rho
    long_down = -theta_neg / rho
    # Long-run gap = (-theta+) - (-theta-) = (theta- - theta+) / rho.
    gradient = np.zeros(len(names), dtype=float)
    gradient[idx[rho_name]] = -(theta_neg - theta_pos) / (rho ** 2)
    gradient[idx[pos_name]] = -1.0 / rho
    gradient[idx[neg_name]] = 1.0 / rho
    variance = float(gradient @ covariance @ gradient.T)
    se = float(np.sqrt(max(variance, 0.0)))
    gap = long_up - long_down
    return {
        "long_run_up": float(long_up),
        "long_run_down": float(long_down),
        "long_run_gap": float(gap),
        "long_run_gap_se": se,
        "long_run_gap_ci_low": float(gap - 1.96 * se),
        "long_run_gap_ci_high": float(gap + 1.96 * se),
    }


def estimate_nardl(
    commodity: str,
    geography: str,
    source_mode: str = "observed",
    minimum_months: int = 60,
    maximum_lag: int = 3,
    start_month: str | None = None,
    end_month: str | None = None,
) -> dict[str, Any]:
    """Estimate a nonlinear ARDL/UECM on log monthly matched retail/wholesale prices.

    Positive and negative wholesale log changes are decomposed into partial sums.
    The model is only considered interpretable when the monthly panel is continuous,
    integration diagnostics do not indicate I(2), and the bounds test supports a
    level relationship. Results remain observational, not causal.
    """
    panel, panel_info = build_monthly_matched_panel(commodity, geography, source_mode, start_month, end_month)
    if panel.empty or not panel_info.get("monthly_continuity", False):
        return {"status": "insufficient_data", "panel": panel_info,
                "reason": panel_info.get("reason", "An equally spaced monthly panel is required.")}
    if len(panel) < minimum_months:
        return {"status": "insufficient_data", "panel": panel_info,
                "minimum_months": minimum_months,
                "reason": f"Only {len(panel)} continuous monthly observations are available; at least {minimum_months} are required."}

    work = panel.copy()
    work["log_retail"] = np.log(work["retail"].astype(float))
    work["log_wholesale"] = np.log(work["wholesale"].astype(float))
    delta_wholesale = work["log_wholesale"].diff().fillna(0.0)
    work["wholesale_pos"] = delta_wholesale.clip(lower=0).cumsum()
    work["wholesale_neg"] = delta_wholesale.clip(upper=0).cumsum()

    diagnostics = [
        integration_diagnostic(work["log_retail"], "log_retail"),
        integration_diagnostic(work["log_wholesale"], "log_wholesale"),
        integration_diagnostic(work["wholesale_pos"], "positive_partial_sum"),
        integration_diagnostic(work["wholesale_neg"], "negative_partial_sum"),
    ]
    if any(item.i2_warning for item in diagnostics):
        return {"status": "model_not_suitable", "panel": panel_info,
                "integration_diagnostics": [item.to_dict() for item in diagnostics],
                "reason": "At least one series may be I(2). Standard ARDL bounds inference is not valid if any model variable is I(2)."}

    endog = pd.Series(work["log_retail"].to_numpy(), name="log_retail")
    exog = pd.DataFrame({
        "wholesale_pos": work["wholesale_pos"].to_numpy(),
        "wholesale_neg": work["wholesale_neg"].to_numpy(),
    })
    max_lag = max(1, min(int(maximum_lag), 4))
    candidates: list[tuple[float, int, int, Any]] = []
    candidate_errors: list[str] = []
    for p in range(1, max_lag + 1):
        for q in range(1, max_lag + 1):
            try:
                model = UECM(endog, lags=p, exog=exog, order=q, trend="c",
                              seasonal=True, period=12, hold_back=max_lag)
                fitted = model.fit()
                candidates.append((float(fitted.aic), p, q, fitted))
            except Exception as exc:
                candidate_errors.append(f"p={p}, q={q}: {exc}")
    if not candidates:
        return {"status": "model_error", "panel": panel_info,
                "reason": "No valid UECM lag specification could be estimated.",
                "candidate_errors": candidate_errors[:10]}

    _, selected_p, selected_q, base_result = min(candidates, key=lambda item: item[0])
    hac_lags = max(1, min(12, int(round(len(work) ** (1 / 3)))))
    try:
        result = base_result.model.fit(cov_type="HAC", cov_kwds={"maxlags": hac_lags}, use_t=True)
    except Exception:
        result = base_result

    try:
        bounds = result.bounds_test(case=3, cov_type="nonrobust", asymptotic=True)
        bounds_stat = float(bounds.statistic if hasattr(bounds, "statistic") else bounds.stat)
        pvalues = bounds.pvalue if hasattr(bounds, "pvalue") else bounds.p_values
        lower_p = float(pvalues["lower"])
        upper_p = float(pvalues["upper"])
        if upper_p < 0.05:
            cointegration_status = "bounds_test_supports_level_relationship"
        elif lower_p > 0.10:
            cointegration_status = "bounds_test_does_not_support_level_relationship"
        else:
            cointegration_status = "bounds_test_inconclusive"
    except Exception as exc:
        bounds_stat = lower_p = upper_p = None
        cointegration_status = "bounds_test_error"
        bounds_error = str(exc)

    params = result.params
    rho = float(params.get("log_retail.L1", np.nan))
    theta_pos = float(params.get("wholesale_pos.L1", np.nan))
    theta_neg = float(params.get("wholesale_neg.L1", np.nan))
    short_pos_names = [name for name in result.model.exog_names if name.startswith("D.wholesale_pos.L")]
    short_neg_names = [name for name in result.model.exog_names if name.startswith("D.wholesale_neg.L")]
    short_pos = float(sum(float(params[name]) for name in short_pos_names))
    short_neg = float(sum(float(params[name]) for name in short_neg_names))

    long_test = _wald_test(result, {"wholesale_pos.L1": 1, "wholesale_neg.L1": -1})
    short_restriction = {name: 1 for name in short_pos_names}
    short_restriction.update({name: -1 for name in short_neg_names})
    short_test = _wald_test(result, short_restriction) if short_restriction else {"statistic": None, "pvalue": None, "df_num": None}
    lr = _long_run_gap_with_ci(result, "log_retail.L1", "wholesale_pos.L1", "wholesale_neg.L1")

    try:
        residuals = pd.Series(result.resid).dropna()
        lb_lag = max(1, min(12, len(residuals) // 5))
        ljung_box_p = float(acorr_ljungbox(residuals, lags=[lb_lag], return_df=True)["lb_pvalue"].iloc[0])
    except Exception:
        ljung_box_p = None
    try:
        arch_p = float(het_arch(pd.Series(result.resid).dropna(), nlags=max(1, min(12, len(result.resid) // 5)))[1])
    except Exception:
        arch_p = None

    level_interpretable = cointegration_status == "bounds_test_supports_level_relationship" and rho < 0
    asymmetry_detected = bool(
        level_interpretable and long_test.get("pvalue") is not None and long_test["pvalue"] < 0.05
    )
    if not level_interpretable:
        interpretation = (
            "The bounds test does not establish a stable long-run level relationship in this sample. "
            "Do not interpret long-run multipliers as an established equilibrium or claim asymmetric price transmission."
        )
    elif asymmetry_detected:
        interpretation = (
            "The estimated positive and negative long-run wholesale-price responses differ at the 5% level in this sample. "
            "This is evidence of sample-specific asymmetric association, not proof of market power or causation."
        )
    else:
        interpretation = (
            "The model does not find statistically significant long-run asymmetry at the 5% level. "
            "This does not prove that price adjustments are symmetric in every market or period."
        )

    fitted_values = np.asarray(result.fittedvalues, dtype=float).reshape(-1)
    residual_values = np.asarray(result.resid, dtype=float).reshape(-1)
    dependent = fitted_values + residual_values
    residual_sum = float(np.sum((dependent - fitted_values) ** 2))
    total_sum = float(np.sum((dependent - float(np.mean(dependent))) ** 2))
    r_squared = 1.0 - residual_sum / total_sum if total_sum > 0 else None

    return {
        "status": "nardl_result",
        "commodity": commodity,
        "geography": geography,
        "frequency": "monthly mean of exact same-date matched published observations",
        "panel": panel_info,
        "observations_used": int(result.nobs),
        "selected_lags": {"retail_differences_p": selected_p, "wholesale_partial_sum_q": selected_q,
                          "selection_criterion": "AIC over p/q grid with common hold-back",
                          "seasonal_controls": "11 monthly seasonal indicators (period=12)"},
        "integration_diagnostics": [item.to_dict() for item in diagnostics],
        "bounds_test": {
            "case": 3,
            "covariance": "nonrobust; classical PSS critical values",
            "statistic": bounds_stat,
            "lower_pvalue": lower_p,
            "upper_pvalue": upper_p,
            "status": cointegration_status,
            "error": locals().get("bounds_error"),
        },
        "error_correction_coefficient": rho,
        "long_run": {
            **lr,
            "positive_partial_sum_coefficient": theta_pos,
            "negative_partial_sum_coefficient": theta_neg,
            "symmetry_wald_test": long_test,
            "interpretable": level_interpretable,
            "interpretation_unit": "log elasticity: approximate % retail-price response to 1% cumulative wholesale-price movement",
        },
        "short_run": {
            "positive_response_sum": short_pos,
            "negative_response_sum": short_neg,
            "symmetry_wald_test": short_test,
            "positive_terms": short_pos_names,
            "negative_terms": short_neg_names,
        },
        "diagnostics": {
            "r_squared": r_squared,
            "aic": float(result.aic),
            "bic": float(result.bic),
            "ljung_box_pvalue": ljung_box_p,
            "arch_lm_pvalue": arch_p,
            "hac_maxlags": hac_lags,
        },
        "asymmetry_detected": asymmetry_detected,
        "interpretation": interpretation,
        "limitations": [
            "Associational time-series model; it does not by itself identify a causal mechanism or prove market power.",
            "Requires matched same-source, same-market, same-commodity, same-date and same-unit observations.",
            "Standard ARDL bounds inference is unsuitable if any variable is I(2); stationarity tests have limited power and require judgement.",
            "The model does not yet include seasonality, inventories, quality, freight, tax or market fixed effects.",
            "Monthly aggregation reduces daily noise but can hide short-lived price changes.",
            "DoCA historical snapshots and current daily feeds have different coverage; only continuous matched months are used.",
            "The India Data Portal historical resource has no unit column; its current-DoCA unit mapping is provisional until source-year conventions are checked.",
        ],
        "model": "Nonlinear ARDL / Unrestricted Error Correction Model (NARDL-UECM)",
        "method_reference": "Shin, Yu & Greenwood-Nimmo (2014), Modelling Asymmetric Cointegration and Dynamic Multipliers in a Nonlinear ARDL Framework.",
    }


def analyze_price_recovery(
    commodity: str,
    geography: str,
    source_mode: str = "observed",
    wholesale_drop_threshold_pct: float = 5.0,
    lookback_months: int = 3,
    forward_months: int = 3,
    start_month: str | None = None,
    end_month: str | None = None,
) -> dict[str, Any]:
    """Describe retail response after wholesale prices retreat from a recent peak.

    Events are descriptive and are not interpreted as causal evidence. The function
    requires exact matched data and a continuous monthly panel; it reports response
    at the event month and subsequent horizons when observations exist.
    """
    panel, info = build_monthly_matched_panel(commodity, geography, source_mode, start_month, end_month)
    if panel.empty or not info.get("monthly_continuity", False):
        return {"status": "insufficient_data", "panel": info,
                "reason": info.get("reason", "A continuous matched monthly panel is required.")}
    minimum = max(lookback_months + 2, 12)
    if len(panel) < minimum:
        return {"status": "insufficient_data", "panel": info,
                "reason": f"At least {minimum} monthly observations are required for recovery-event analysis."}

    events: list[dict[str, Any]] = []
    last_event_position = -forward_months - 1
    for position in range(lookback_months, len(panel)):
        if position - last_event_position <= forward_months:
            continue
        window_start = max(0, position - lookback_months)
        previous_window = panel.iloc[window_start:position]
        peak_local = int(previous_window["wholesale"].astype(float).to_numpy().argmax())
        peak_position = window_start + peak_local
        wholesale_peak = float(panel.iloc[peak_position]["wholesale"])
        wholesale_event = float(panel.iloc[position]["wholesale"])
        if wholesale_peak <= 0:
            continue
        wholesale_drop_pct = (wholesale_event / wholesale_peak - 1.0) * 100.0
        if wholesale_drop_pct > -abs(wholesale_drop_threshold_pct):
            continue

        retail_peak = float(panel.iloc[peak_position]["retail"])
        retail_event = float(panel.iloc[position]["retail"])
        retail_change_pct = (retail_event / retail_peak - 1.0) * 100.0 if retail_peak else None
        retail_recovery_pct = -retail_change_pct if retail_change_pct is not None else None
        wholesale_recovery_pct = -wholesale_drop_pct
        observation = {
            "wholesale_peak_month": str(panel.iloc[peak_position]["month"]),
            "wholesale_retreat_month": str(panel.iloc[position]["month"]),
            "wholesale_peak_price": wholesale_peak,
            "wholesale_retreat_price": wholesale_event,
            "retail_price_at_wholesale_peak": retail_peak,
            "retail_price_at_wholesale_retreat": retail_event,
            "wholesale_decline_pct": wholesale_drop_pct,
            "retail_change_from_peak_pct": retail_change_pct,
            "retail_recovery_pct_from_peak": retail_recovery_pct,
            "wholesale_recovery_pct_from_peak": wholesale_recovery_pct,
            "recovery_gap_percentage_points": wholesale_recovery_pct - (retail_recovery_pct or 0.0),
            "forward_observations": {},
        }
        for horizon in range(1, max(1, min(int(forward_months), 6)) + 1):
            future_position = position + horizon
            if future_position >= len(panel):
                observation["forward_observations"][f"month_{horizon}"] = None
                continue
            future_retail = float(panel.iloc[future_position]["retail"])
            future_wholesale = float(panel.iloc[future_position]["wholesale"])
            observation["forward_observations"][f"month_{horizon}"] = {
                "month": str(panel.iloc[future_position]["month"]),
                "retail_price": future_retail,
                "wholesale_price": future_wholesale,
                "retail_change_from_peak_pct": (future_retail / retail_peak - 1.0) * 100.0 if retail_peak else None,
                "wholesale_change_from_peak_pct": (future_wholesale / wholesale_peak - 1.0) * 100.0 if wholesale_peak else None,
            }
        events.append(observation)
        last_event_position = position

    return {
        "status": "ok",
        "commodity": commodity,
        "geography": geography,
        "panel": info,
        "parameters": {
            "wholesale_drop_threshold_pct": abs(wholesale_drop_threshold_pct),
            "lookback_months": lookback_months,
            "forward_months": forward_months,
        },
        "event_count": len(events),
        "events": events,
        "interpretation": (
            "These episodes show how observed retail prices moved after wholesale prices fell from recent peaks. "
            "They do not establish why retail prices behaved this way or prove that the wholesale decline should have passed through one-for-one."
        ),
        "limitations": [
            "Events are descriptive, not causal estimates.",
            "The source series must represent comparable products, quality, geography, measurement units and dates.",
            "Wholesale price is not total retail cost; freight, storage, processing, taxes and inventory can differ.",
            "The lookback peak is a mechanical event definition, not necessarily the economically relevant cost peak.",
            "Historical India Data Portal unit mappings are provisional because the source resource does not expose a unit column.",
        ],
    }
