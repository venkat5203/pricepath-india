from pricepath import db


def test_invalid_observation_is_rejected_and_logged(monkeypatch, tmp_path):
    database_file = tmp_path / "test_pricepath.db"
    monkeypatch.setattr(db, "database_path", lambda: database_file)
    db.init_db()
    good = {
        "source": "TEST", "source_record_id": "good-1", "observed_date": "2026-12-01",
        "commodity": "Rice", "geography": "Test Market", "price_type": "retail",
        "price_value": 42.0, "base_unit": "kg", "source_unit": "INR/kg", "market_level": "test",
    }
    bad = dict(good, source_record_id="bad-1", price_value=-1)
    received, saved = db.insert_observations([good, bad])
    assert received == 2
    assert saved == 1
    issues = db.fetch_all("SELECT * FROM data_quality_issues")
    assert len(issues) == 1
    assert issues[0]["issue_type"] == "invalid_value"
