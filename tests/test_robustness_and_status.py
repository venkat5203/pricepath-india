from datetime import date
import pandas as pd
import numpy as np
from pricepath.services.robustness import walk_forward_backtest, fixed_break_test
from pricepath.services import coverage

def panel(n=84):
    rng=np.random.default_rng(123)
    w=30*np.exp(np.cumsum(rng.normal(0,.03,n)))
    r=1.25*w*np.exp(rng.normal(0,.015,n))
    return pd.DataFrame({"month":pd.period_range("2015-01",periods=n,freq="M").astype(str), "retail":r, "wholesale":w})

def test_backtest_does_not_use_target_month_wholesale():
    frame=panel()
    original=walk_forward_backtest(frame)
    frame.loc[60,"wholesale"] *= 100
    revised=walk_forward_backtest(frame)
    assert original["status"]=="backtest_result"
    assert original["test_months"]==24
    assert original["predictions"][0]["lagged_model"]==revised["predictions"][0]["lagged_model"]
    assert original["predictions"][0]["trained_through"]=="2019-12"

def test_backtest_rejects_small_panel():
    assert walk_forward_backtest(panel(60))["status"]=="insufficient_data"

def test_fixed_break_checks_sample_size():
    assert fixed_break_test(panel(), "2015-02")["status"]=="insufficient_segments"
    result=fixed_break_test(panel(), "2018-07")
    assert result["status"]=="exploratory_result"
    assert 0 <= result["joint_pvalue"] <= 1

def test_source_health_never_labels_archive_or_simulation_live(monkeypatch):
    def row(source, age, simulated=0):
        return dict(source=source,market_level="state_average",is_simulated=simulated,
                    latest_observed_date="2023-01-01",last_retrieved_at="2026-12-25T00:00:00Z",
                    observation_age_days=age,observations=10)
    monkeypatch.setattr(coverage,"source_coverage_report",lambda:{"price_series":[
        row("IDP_DOCA_HISTORICAL",1000),row("DOCA_PRICE_MONITORING",10),
        row("DOCA_PRICE_MONITORING",1),row("SIMULATOR",1,1)],"arrival_series":[]})
    result=coverage.public_source_health()
    assert [x["status"] for x in result["series"]]==["historical_archive","stale","current"]
