from types import SimpleNamespace

import pytest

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

    result = pipeline.run_sync(sync_id="test-sync-123")
    assert result["sync_id"] == "test-sync-123"
    assert len(result["sources"]) == 4
    assert all(item["status"] == "success" for item in result["sources"])
    assert len(db.fetch_all("SELECT * FROM price_observations")) == 3
    assert len(db.fetch_all("SELECT * FROM market_arrivals")) == 1
    source_runs = db.fetch_all("SELECT * FROM source_runs")
    run_names = {row["source"] for row in source_runs}
    assert "CEDA_AGMARKNET_ARRIVALS" in run_names
    assert all(row["status"] == "success" for row in source_runs)
    assert all(__import__("json").loads(row["details_json"])["sync_id"] == "test-sync-123" for row in source_runs)
    assert all(row["finished_at"] for row in source_runs)


def test_sync_prefers_authenticated_ceda_portal_when_key_is_configured(monkeypatch, tmp_path):
    db_file = tmp_path / "portal-pipeline.db"
    monkeypatch.setattr(db, "database_path", lambda: db_file)
    db.init_db()
    monkeypatch.setattr(pipeline, "settings", SimpleNamespace(
        doca_retail_url="retail",
        doca_wholesale_url="wholesale",
        ceda_enabled=True,
        ceda_arrivals_enabled=True,
        ceda_api_key="configured-server-side-key",
    ))
    monkeypatch.setattr(pipeline, "fetch_doca_report", lambda url, price_type: [
        _price_record(f"{price_type}-rice", price_type, 48.0 if price_type == "retail" else 40.0)
    ])
    monkeypatch.setattr(pipeline, "fetch_telangana_ceda_portal_prices", lambda: [{
        "source": "CEDA_AGMARKNET_V1", "source_record_id": "portal-price", "observed_date": "2026-12-08",
        "commodity": "Onion", "geography": "Telangana, Hyderabad", "price_type": "mandi_modal",
        "price_value": 4400.0, "base_unit": "source_price_unit",
        "source_unit": "CEDA API modal price (published unit; unconverted)",
        "market_level": "district_aggregate", "is_simulated": False,
    }])
    monkeypatch.setattr(pipeline, "fetch_telangana_ceda_portal_arrivals", lambda: [{
        "source": "CEDA_AGMARKNET_V1", "source_record_id": "portal-arrival", "observed_date": "2026-12-08",
        "commodity": "Onion", "geography": "Telangana, Hyderabad", "quantity_value": 125.0,
        "source_unit": "CEDA API quantity (published unit; not exposed in response)",
        "market_level": "district_aggregate", "is_simulated": False,
    }])

    result = pipeline.run_sync(sync_id="portal-sync")
    source_names = [item["source"] for item in result["sources"]]

    assert source_names == [
        "DOCA_RETAIL",
        "DOCA_WHOLESALE",
        "CEDA_AGMARKNET_V1_PRICES",
        "CEDA_AGMARKNET_V1_ARRIVALS",
    ]
    assert all(item["status"] == "success" for item in result["sources"])
    assert len(db.fetch_all("SELECT * FROM price_observations WHERE source='CEDA_AGMARKNET_V1'")) == 1
    assert len(db.fetch_all("SELECT * FROM market_arrivals WHERE source='CEDA_AGMARKNET_V1'")) == 1


def test_sync_backs_off_after_ceda_rate_limit(monkeypatch, tmp_path):
    db_file = tmp_path / "ceda-rate-limit.db"
    monkeypatch.setattr(db, "database_path", lambda: db_file)
    db.init_db()

    run_id = db.start_source_run("CEDA_AGMARKNET_V1_PRICES", db.utc_now())
    db.finish_source_run(
        run_id,
        "failed",
        error_message="CEDA API rate limit reached (429)",
    )

    monkeypatch.setattr(pipeline, "settings", SimpleNamespace(
        doca_retail_url="retail",
        doca_wholesale_url="wholesale",
        ceda_enabled=True,
        ceda_arrivals_enabled=True,
        ceda_api_key="configured-server-side-key",
        ceda_sync_interval_seconds=30 * 24 * 60 * 60,
        ceda_rate_limit_backoff_seconds=24 * 60 * 60,
    ))
    monkeypatch.setattr(pipeline, "fetch_doca_report", lambda url, price_type: [
        _price_record(f"{price_type}-rice", price_type, 48.0 if price_type == "retail" else 40.0)
    ])
    monkeypatch.setattr(
        pipeline,
        "fetch_telangana_ceda_portal_prices",
        lambda: pytest.fail("rate-limited CEDA prices must not be fetched again"),
    )
    monkeypatch.setattr(
        pipeline,
        "fetch_telangana_ceda_portal_arrivals",
        lambda: pytest.fail("rate-limited CEDA arrivals must not be fetched again"),
    )

    result = pipeline.run_sync(sync_id="rate-limit-skip")
    ceda_results = result["sources"][2:]

    assert [item["status"] for item in ceda_results] == [
        "skipped_rate_limited",
        "skipped_rate_limited",
    ]
    assert all("cooldown" in item["message"] for item in ceda_results)


def test_sync_skips_recently_successful_monthly_ceda_imports(monkeypatch, tmp_path):
    db_file = tmp_path / "monthly-ceda.db"
    monkeypatch.setattr(db, "database_path", lambda: db_file)
    db.init_db()
    for source_name in ("CEDA_AGMARKNET_V1_PRICES", "CEDA_AGMARKNET_V1_ARRIVALS"):
        run_id = db.start_source_run(source_name, db.utc_now())
        db.finish_source_run(run_id, "success", 1, 1)

    monkeypatch.setattr(pipeline, "settings", SimpleNamespace(
        doca_retail_url="retail",
        doca_wholesale_url="wholesale",
        ceda_enabled=True,
        ceda_arrivals_enabled=True,
        ceda_api_key="configured-server-side-key",
        ceda_sync_interval_seconds=30 * 24 * 60 * 60,
    ))
    monkeypatch.setattr(pipeline, "fetch_doca_report", lambda url, price_type: [
        _price_record(f"{price_type}-rice", price_type, 48.0 if price_type == "retail" else 40.0)
    ])
    monkeypatch.setattr(
        pipeline,
        "fetch_telangana_ceda_portal_prices",
        lambda: pytest.fail("recent monthly CEDA prices must not be fetched again"),
    )
    monkeypatch.setattr(
        pipeline,
        "fetch_telangana_ceda_portal_arrivals",
        lambda: pytest.fail("recent monthly CEDA arrivals must not be fetched again"),
    )

    result = pipeline.run_sync(sync_id="monthly-skip")
    ceda_results = result["sources"][2:]

    assert [item["status"] for item in ceda_results] == ["skipped_recent", "skipped_recent"]
    assert all("updated monthly" in item["message"] for item in ceda_results)
    source_runs = db.fetch_all(
        """SELECT current.source, current.status
           FROM source_runs AS current
           WHERE current.source LIKE 'CEDA_AGMARKNET_V1_%'
             AND current.id = (
               SELECT MAX(previous.id) FROM source_runs AS previous
               WHERE previous.source = current.source
             )"""
    )
    assert len(source_runs) == 2
    assert all(row["status"] == "skipped_recent" for row in source_runs)
