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



def test_household_basket_uses_matching_historical_observations(monkeypatch):
    import pandas as pd
    from pricepath.services import analytics

    frame = pd.DataFrame([
        {"commodity": "Rice", "geography": "India", "price_type": "retail", "base_unit": "kg", "source": "DOCA_PRICE_MONITORING", "market_level": "national_average", "observed_date": "2026-12-02", "price_value": 50.0},
        {"commodity": "Rice", "geography": "India", "price_type": "retail", "base_unit": "kg", "source": "DOCA_PRICE_MONITORING", "market_level": "national_average", "observed_date": "2026-12-09", "price_value": 54.0},
        {"commodity": "Eggs", "geography": "India", "price_type": "retail", "base_unit": "dozen", "source": "DOCA_PRICE_MONITORING", "market_level": "national_average", "observed_date": "2026-12-02", "price_value": 80.0},
        {"commodity": "Eggs", "geography": "India", "price_type": "retail", "base_unit": "dozen", "source": "DOCA_PRICE_MONITORING", "market_level": "national_average", "observed_date": "2026-12-09", "price_value": 85.0},
    ])
    monkeypatch.setattr(analytics, "load_prices", lambda **kwargs: frame)

    result = analytics.household_basket_impact({"Rice": 2, "Eggs": 1}, "India", comparison_days=7)

    assert result["status"] == "ok"
    assert result["current_basket_cost"] == 193.0
    assert result["comparison_basket_cost"] == 180.0
    assert result["additional_cost"] == 13.0
    assert result["compared_items"] == 2
    assert result["comparison_complete"] is True
    eggs = next(item for item in result["line_items"] if item["commodity"] == "Eggs")
    assert eggs["base_unit"] == "dozen"
    assert eggs["comparison_observation_date"] == "2026-12-02"


def test_household_basket_excludes_stale_items_and_does_not_invent_comparisons(monkeypatch):
    import pandas as pd
    from pricepath.services import analytics

    frame = pd.DataFrame([
        {"commodity": "Rice", "geography": "India", "price_type": "retail", "base_unit": "kg", "source": "DOCA_PRICE_MONITORING", "market_level": "national_average", "observed_date": "2026-12-09", "price_value": 54.0},
        {"commodity": "Potato", "geography": "India", "price_type": "retail", "base_unit": "kg", "source": "DOCA_PRICE_MONITORING", "market_level": "national_average", "observed_date": "2026-12-01", "price_value": 20.0},
    ])
    monkeypatch.setattr(analytics, "load_prices", lambda **kwargs: frame)

    result = analytics.household_basket_impact({"Rice": 2, "Potato": 1}, "India", comparison_days=7)

    assert result["status"] == "ok"
    assert result["current_basket_cost"] == 108.0
    assert result["comparison_basket_cost"] is None
    assert result["additional_cost"] is None
    assert result["compared_items"] == 0
    assert "Potato" in result["missing_commodities"]
    assert "older than the newest report" in next(item["reason"] for item in result["unavailable_items"] if item["commodity"] == "Potato")



def test_household_basket_rejects_distant_comparison_baseline(monkeypatch):
    import pandas as pd
    from pricepath.services import analytics

    frame = pd.DataFrame([
        {"commodity": "Rice", "geography": "India", "price_type": "retail", "base_unit": "kg", "source": "DOCA_PRICE_MONITORING", "market_level": "national_average", "observed_date": "2026-11-27", "price_value": 45.0},
        {"commodity": "Rice", "geography": "India", "price_type": "retail", "base_unit": "kg", "source": "DOCA_PRICE_MONITORING", "market_level": "national_average", "observed_date": "2026-12-09", "price_value": 54.0},
    ])
    monkeypatch.setattr(analytics, "load_prices", lambda **kwargs: frame)

    result = analytics.household_basket_impact({"Rice": 2}, "India", comparison_days=7)

    assert result["status"] == "ok"
    assert result["current_basket_cost"] == 108.0
    assert result["comparison_basket_cost"] is None
    assert result["additional_cost"] is None
    assert result["compared_items"] == 0
    assert "close matching observation from the comparison period" in result["unavailable_items"][0]["reason"]
