from datetime import date, timedelta

from pricepath.services.analytics import estimate_asymmetric_pass_through


def test_asymmetry_model_returns_insufficient_when_series_is_short(monkeypatch):
    import pandas as pd
    from pricepath.services import analytics

    frame = pd.DataFrame({
        "commodity": ["Rice"] * 5,
        "geography": ["India"] * 5,
        "observed_date": pd.to_datetime([date.today() - timedelta(days=x) for x in range(5)]),
        "base_unit": ["kg"] * 5,
        "source": ["DOCA_PRICE_MONITORING"] * 5,
        "retail": [50, 51, 52, 53, 54],
        "wholesale": [40, 41, 42, 43, 44],
    })
    monkeypatch.setattr(analytics, "paired_retail_wholesale", lambda **kwargs: frame)
    result = estimate_asymmetric_pass_through("Rice", "India", minimum_pairs=30)
    assert result["status"] == "insufficient_data"
    assert result["matched_observations"] == 5


def test_demo_scenario_models_faster_upward_than_downward_pass_through(monkeypatch):
    import pandas as pd
    from pricepath.services import analytics
    from pricepath.simulator import build_demo_records

    records = [row for row in build_demo_records(days=240, end_date=date(2026, 12, 8)) if row["commodity"] == "Onion"]
    frame = pd.DataFrame(records)
    wide = frame.pivot_table(
        index=["commodity", "geography", "observed_date", "base_unit", "source"],
        columns="price_type", values="price_value", aggfunc="last"
    ).reset_index()
    wide["observed_date"] = pd.to_datetime(wide["observed_date"])
    monkeypatch.setattr(analytics, "paired_retail_wholesale", lambda **kwargs: wide)
    result = analytics.estimate_asymmetric_pass_through(
        "Onion", "SIMULATED - Telangana sample market", source_mode="simulated", minimum_pairs=30
    )
    assert result["status"] == "exploratory_result"
    assert result["beta_up"] > result["beta_down"]
    assert result["matched_observations"] >= 30
