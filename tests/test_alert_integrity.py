from pricepath import db, pipeline


def price(record_id, date, amount, **kwargs):
    return {"source": "DOCA_PRICE_MONITORING", "source_record_id": record_id, "observed_date": date,
            "commodity": "Onion", "geography": "India", "price_type": "retail", "price_value": amount,
            "base_unit": "kg", "source_unit": "1 kg", "market_level": "national_average", **kwargs}


def test_alerts_compare_exact_recent_valid_series(monkeypatch, tmp_path):
    monkeypatch.setattr(db, "database_path", lambda: tmp_path / "alert.db")
    db.init_db()
    db.insert_observations([
        price("old", "2026-11-24", 40),
        price("recent", "2026-12-24", 50, market_level="other"),
        price("invalid", "2026-12-24", 50, quality_status="unit_unverified"),
        price("archived", "2026-12-24", 60, source="IDP_DOCA_HISTORICAL"),
        price("future", "2026-12-26", 60),
    ])
    assert pipeline.generate_price_alerts(as_of_date="2026-12-25") == 0
    db.insert_observations([price("future", "2026-12-24", 50)])
    assert pipeline.generate_price_alerts(as_of_date="2026-12-25") == 1
    alerts = db.fetch_all("SELECT * FROM alerts")
    assert len(alerts) == 1
    assert "25.0%" in alerts[0]["message"]
    assert pipeline.generate_price_alerts(as_of_date="2026-12-25") == 0


def test_stale_history_not_alerted_and_simulation_separate(monkeypatch, tmp_path):
    monkeypatch.setattr(db, "database_path", lambda: tmp_path / "alert.db")
    db.init_db()
    db.insert_observations([price("a","2025-03-01",20),price("b","2025-04-01",100)])
    assert pipeline.generate_price_alerts(as_of_date="2026-12-25") == 0
    db.insert_observations([price("s1","2026-11-24",40, source="SIMULATOR", is_simulated=True, quality_status="synthetic"),
                            price("s2","2026-12-24",80, source="SIMULATOR", is_simulated=True, quality_status="synthetic")])
    assert pipeline.generate_price_alerts("simulated",as_of_date="2026-12-25") == 1
    assert db.fetch_all("SELECT is_simulated FROM alerts")[0]["is_simulated"] == 1


def test_nonfinite_and_unit_correction(monkeypatch,tmp_path):
    monkeypatch.setattr(db, "database_path", lambda: tmp_path / "valid.db")
    db.init_db()
    assert db.insert_observations([price("nan","2026-12-25",float("nan")),price("inf","2026-12-25",float("inf"))]) == (2,0)
    db.insert_observations([price("same","2026-12-25",5000,base_unit="unit_unverified",source_unit="unverified",quality_status="unit_unverified")])
    db.insert_observations([price("same","2026-12-25",50,source_unit="100 kg")])
    row = db.fetch_all("SELECT * FROM price_observations")[0]
    assert row["base_unit"] == "kg" and row["source_unit"] == "100 kg" and row["price_value"] == 50
    record = {"source":"TEST","source_record_id":"arrival","observed_date":"2026-12-25","commodity":"Onion","geography":"India","quantity_value":float("inf"),"source_unit":"kg","market_level":"market"}
    assert db.insert_market_arrivals([record]) == (1,0)
