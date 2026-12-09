from pricepath import db


def test_market_arrivals_persist_separately_from_price_observations(monkeypatch, tmp_path):
    database_file = tmp_path / "test_pricepath_arrivals.db"
    monkeypatch.setattr(db, "database_path", lambda: database_file)
    db.init_db()
    record = {
        "source": "CEDA_AGMARKNET", "source_record_id": "arrival-1",
        "observed_date": "2026-12-01", "commodity": "Onion", "geography": "Telangana, Test Mandi",
        "quantity_value": 125, "source_unit": "source-reported unit not exposed",
        "market_level": "mandi_market", "is_simulated": False,
        "metadata": {"unit_verified": False},
    }
    received, saved = db.insert_market_arrivals([record])
    assert (received, saved) == (1, 1)
    rows = db.fetch_all("SELECT * FROM market_arrivals")
    assert len(rows) == 1
    assert rows[0]["quantity_value"] == 125
    assert db.fetch_all("SELECT * FROM price_observations") == []


def test_invalid_market_arrival_is_rejected_and_logged(monkeypatch, tmp_path):
    database_file = tmp_path / "test_pricepath_arrivals_invalid.db"
    monkeypatch.setattr(db, "database_path", lambda: database_file)
    db.init_db()
    record = {
        "source": "CEDA_AGMARKNET", "source_record_id": "arrival-bad",
        "observed_date": "not-a-date", "commodity": "Onion", "geography": "Telangana",
        "quantity_value": -3, "source_unit": "unknown", "market_level": "state_aggregate",
    }
    received, saved = db.insert_market_arrivals([record])
    assert (received, saved) == (1, 0)
    issues = db.fetch_all("SELECT * FROM data_quality_issues")
    assert len(issues) == 1
    assert issues[0]["issue_type"] == "arrival_invalid_value"
