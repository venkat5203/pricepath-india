from __future__ import annotations

import numpy as np
import pandas as pd

import pricepath.services.econometrics as econometrics


def _synthetic_matched_monthly(n: int = 180) -> pd.DataFrame:
    rng = np.random.default_rng(812)
    changes = rng.normal(0, 0.035, n)
    changes[0] = 0.0
    positive = np.cumsum(np.maximum(changes, 0.0))
    negative = np.cumsum(np.minimum(changes, 0.0))
    residual = np.zeros(n)
    for index in range(1, n):
        residual[index] = 0.45 * residual[index - 1] + rng.normal(0, 0.009)
    log_retail = np.log(150) + 0.72 * positive + 0.28 * negative + residual
    log_wholesale = np.log(100) + positive + negative
    return pd.DataFrame({
        "commodity": "Onion",
        "geography": "Telangana",
        "observed_date": pd.date_range("2010-01-01", periods=n, freq="ME"),
        "retail": np.exp(log_retail),
        "wholesale": np.exp(log_wholesale),
        "matched_days": 20,
        "base_unit": "kg",
        "source": "TEST",
        "market_level": "state_average",
    })


def test_nardl_estimates_asymmetric_cointegrated_series(monkeypatch):
    frame = _synthetic_matched_monthly()
    monkeypatch.setattr(econometrics, "paired_retail_wholesale", lambda **kwargs: frame.copy())
    result = econometrics.estimate_nardl("Onion", "Telangana", minimum_months=60)
    assert result["status"] == "nardl_result"
    assert result["bounds_test"]["status"] == "bounds_test_supports_level_relationship"
    assert result["long_run"]["interpretable"] is True
    assert abs(result["long_run"]["long_run_up"] - 0.72) < 0.10
    assert abs(result["long_run"]["long_run_down"] - 0.28) < 0.10
    assert result["long_run"]["symmetry_wald_test"]["pvalue"] < 0.05
    assert result["asymmetry_detected"] is True


def test_nardl_refuses_insufficient_months(monkeypatch):
    frame = _synthetic_matched_monthly(36)
    monkeypatch.setattr(econometrics, "paired_retail_wholesale", lambda **kwargs: frame.copy())
    result = econometrics.estimate_nardl("Onion", "Telangana", minimum_months=60)
    assert result["status"] == "insufficient_data"
    assert "at least 60" in result["reason"]


def test_monthly_panel_reports_missing_months(monkeypatch):
    frame = _synthetic_matched_monthly(48).drop(index=[12])
    monkeypatch.setattr(econometrics, "paired_retail_wholesale", lambda **kwargs: frame.copy())
    panel, info = econometrics.build_monthly_matched_panel("Onion", "Telangana")
    assert not panel.empty
    assert info["monthly_continuity"] is False
    assert len(info["missing_months"]) == 1


def test_recovery_analysis_returns_events(monkeypatch):
    frame = _synthetic_matched_monthly(48)
    # Force repeated upstream drawdowns while retail adjusts more slowly.
    frame.loc[18:20, "wholesale"] *= 0.82
    frame.loc[18:20, "retail"] *= 0.99
    frame.loc[33:35, "wholesale"] *= 0.80
    frame.loc[33:35, "retail"] *= 0.995
    monkeypatch.setattr(econometrics, "paired_retail_wholesale", lambda **kwargs: frame.copy())
    result = econometrics.analyze_price_recovery("Onion", "Telangana", wholesale_drop_threshold_pct=5)
    assert result["status"] == "ok"
    assert result["event_count"] >= 1
    assert "not causal" in result["limitations"][0]


def test_recovery_analysis_refuses_non_contiguous_months(monkeypatch):
    frame = _synthetic_matched_monthly(36).drop(index=[7])
    monkeypatch.setattr(econometrics, "paired_retail_wholesale", lambda **kwargs: frame.copy())
    result = econometrics.analyze_price_recovery("Onion", "Telangana")
    assert result["status"] == "insufficient_data"
    assert "missing calendar month" in result["reason"]


def test_recovery_analysis_honors_six_month_forward_horizon(monkeypatch):
    frame = _synthetic_matched_monthly(60)
    frame.loc[18:20, "wholesale"] *= 0.82
    frame.loc[18:20, "retail"] *= 0.99
    monkeypatch.setattr(econometrics, "paired_retail_wholesale", lambda **kwargs: frame.copy())
    result = econometrics.analyze_price_recovery(
        "Onion", "Telangana", wholesale_drop_threshold_pct=5, forward_months=6
    )
    assert result["status"] == "ok"
    assert result["parameters"]["forward_months"] == 6
    assert result["events"]
    assert set(result["events"][0]["forward_observations"]) == {
        "month_1", "month_2", "month_3", "month_4", "month_5", "month_6"
    }


def test_historical_idp_panel_surfaces_provisional_unit_mapping_warning(monkeypatch):
    frame = _synthetic_matched_monthly(72)
    frame["source"] = "IDP_DOCA_HISTORICAL"
    monkeypatch.setattr(econometrics, "paired_retail_wholesale", lambda **kwargs: frame.copy())
    _, info = econometrics.build_monthly_matched_panel("Onion", "Telangana")
    assert info["unit_mapping_status"].startswith("provisional_source_field_mapping")
    assert "no unit column" in info["unit_mapping_warning"].lower()


def test_monthly_panel_refuses_blending_sources(monkeypatch):
    frame = _synthetic_matched_monthly(72)
    frame.loc[36:, "source"] = "OTHER"
    monkeypatch.setattr(econometrics, "paired_retail_wholesale", lambda **kwargs: frame.copy())
    panel, info = econometrics.build_monthly_matched_panel("Onion", "Telangana")
    assert panel.empty
    assert "Multiple source" in info["reason"]


def test_explicit_contiguous_month_range_does_not_impute_gap(monkeypatch):
    frame = _synthetic_matched_monthly(84).drop(index=[72])
    monkeypatch.setattr(econometrics, "paired_retail_wholesale", lambda **kwargs: frame.copy())
    _, full = econometrics.build_monthly_matched_panel("Onion", "Telangana")
    assert not full["monthly_continuity"]
    panel, selected = econometrics.build_monthly_matched_panel("Onion", "Telangana", start_month="2010-01", end_month="2015-12")
    assert selected["monthly_continuity"]
    assert len(panel) == 72
