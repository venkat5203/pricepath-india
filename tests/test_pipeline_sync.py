from types import SimpleNamespace

from pricepath import db
from pricepath import pipeline


def _price_record(source_record_id, price_type, price_value):
    return {
        "source": "DOCA_PRICE_MONITORING", "source_record_id": source_record_id,
        "observed_date": "2026-12-07", "commodity": "Rice", "geography": "India",
        "price_type": price_type, "price_value": price_value, "base_unit": "kg",
        "source_unit": "INR/kg", "market_level": "national_average", "is_simulated": False,
    }


def test_sync_persists_price_and_arrival_sources_independently(monkeypatch, tmp_path):
    db_file = tmp_path / "pipeline.db"
    monkeypatch.setattr(db, "database_path", lambda: db_file)
    db.init_db()
    settings = SimpleNamespace(
        doca_retail_url="retail", doca_wholesale_url="wholesale",
        ceda_enabled=True, ceda_arrivals_enabled=True,
    )
    monkeypatch.setattr(pipeline, "settings", settings)
    monkeypatch.setattr(pipeline, "fetch_doca_report", lambda url, price_type: [
        _price_record(f"{price_type}-rice", price_type, 48.0 if price_type == "retail" else 40.0)
    ])
    monkeypatch.setattr(pipeline, "fetch_telangana_agmarknet", lambda: [{
        "source": "CEDA_AGMARKNET", "source_record_id": "mandi-rice", "observed_date": "2026-12-07",
        "commodity": "Rice", "geography": "Telangana, Test Mandi", "price_type": "mandi_modal",
        "price_value": 35.0, "base_unit": "kg", "source_unit": "INR/quintal normalized",
        "market_level": "mandi_market", "is_simulated": False,
    }])
    monkeypatch.setattr(pipeline, "fetch_telangana_agmarknet_arrivals", lambda: [{
        "source": "CEDA_AGMARKNET", "source_record_id": "arrival-rice", "observed_date": "2026-12-07",
        "commodity": "Rice", "geography": "Telangana, Test Mandi", "quantity_value": 75,
        "source_unit": "source-reported unit not exposed", "market_level": "mandi_market",
        "is_simulated": False,
    }])

    result = pipeline.run_sync()
    assert len(result["sources"]) == 4
    assert all(item["status"] == "success" for item in result["sources"])
    assert len(db.fetch_all("SELECT * FROM price_observations")) == 3
    assert len(db.fetch_all("SELECT * FROM market_arrivals")) == 1
    run_names = {row["source"] for row in db.fetch_all("SELECT source FROM source_runs")}
    assert "CEDA_AGMARKNET_ARRIVALS" in run_names
