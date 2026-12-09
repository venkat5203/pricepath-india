from pricepath import db
from pricepath.services.coverage import matchability_report, source_coverage_report


def test_coverage_keeps_price_and_arrival_grains_separate(monkeypatch, tmp_path):
    database_file = tmp_path / "test_coverage.db"
    monkeypatch.setattr(db, "database_path", lambda: database_file)
    db.init_db()
    price = {
        "source": "DOCA_PRICE_MONITORING", "source_record_id": "rice-retail-1",
        "observed_date": "2026-12-07", "commodity": "Rice", "geography": "India",
        "price_type": "retail", "price_value": 48.59, "base_unit": "kg",
        "source_unit": "1 Kg", "market_level": "national_average",
    }
    db.insert_observations([price])
    arrival = {
        "source": "CEDA_AGMARKNET", "source_record_id": "rice-arrival-1",
        "observed_date": "2026-12-07", "commodity": "Rice", "geography": "Telangana",
        "quantity_value": 80, "source_unit": "source-reported unit not exposed",
        "market_level": "state_aggregate",
    }
    db.insert_market_arrivals([arrival])
    report = source_coverage_report()
    assert report["price_series"][0]["observations"] == 1
    assert report["arrival_series"][0]["observations"] == 1
    assert report["arrival_series"][0]["data_mode"] == "OBSERVED"
    assert any("not retail prices" in note for note in report["notes"])


def test_matchability_report_explains_exact_join_requirements(monkeypatch):
    import pandas as pd
    from pricepath.services import coverage

    monkeypatch.setattr(coverage, "paired_retail_wholesale", lambda **kwargs: pd.DataFrame())
    monkeypatch.setattr(coverage, "fetch_all", lambda *args, **kwargs: [])
    report = matchability_report()
    assert report["matched_series"] == []
    assert report["minimum_pairs_for_exploratory_model"] == 30
    assert any("geography" in note for note in report["limitations"])
