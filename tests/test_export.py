from __future__ import annotations

import pandas as pd

from pricepath import db
from pricepath.export import export_powerbi_csv


def _record(source, source_record_id, price_type, price_value, simulated=False, quality="valid"):
    return {
        "source": source,
        "source_record_id": source_record_id,
        "observed_date": "2025-01-15",
        "commodity": "Onion",
        "geography": "Telangana",
        "price_type": price_type,
        "price_value": price_value,
        "base_unit": "kg",
        "source_unit": "1 kg",
        "market_level": "state_average",
        "is_simulated": simulated,
        "quality_status": quality,
        "metadata": {},
    }


def test_powerbi_export_excludes_synthetic_by_default(monkeypatch, tmp_path):
    monkeypatch.setattr(db, "database_path", lambda: tmp_path / "export.db")
    db.init_db()
    db.insert_observations([
        _record("IDP_DOCA_HISTORICAL", "r1", "retail", 50),
        _record("IDP_DOCA_HISTORICAL", "w1", "wholesale", 40),
        _record("SIMULATOR", "sr1", "retail", 55, simulated=True, quality="synthetic"),
        _record("SIMULATOR", "sw1", "wholesale", 42, simulated=True, quality="synthetic"),
    ])
    result = export_powerbi_csv(tmp_path / "exports")
    assert result["simulated_data_included"] is False
    assert result["tables"]["price_observations"]["rows"] == 2
    assert result["tables"]["matched_retail_wholesale"]["rows"] == 1
    prices = pd.read_csv(tmp_path / "exports" / "price_observations.csv")
    assert prices["is_simulated"].sum() == 0


def test_powerbi_export_can_include_labelled_simulated_data(monkeypatch, tmp_path):
    monkeypatch.setattr(db, "database_path", lambda: tmp_path / "export.db")
    db.init_db()
    db.insert_observations([
        _record("IDP_DOCA_HISTORICAL", "r1", "retail", 50),
        _record("IDP_DOCA_HISTORICAL", "w1", "wholesale", 40),
        _record("SIMULATOR", "sr1", "retail", 55, simulated=True, quality="synthetic"),
        _record("SIMULATOR", "sw1", "wholesale", 42, simulated=True, quality="synthetic"),
    ])
    result = export_powerbi_csv(tmp_path / "exports", include_simulated=True)
    assert result["tables"]["price_observations"]["rows"] == 4
    prices = pd.read_csv(tmp_path / "exports" / "price_observations.csv")
    assert prices["is_simulated"].sum() == 2
    assert set(prices["source"]) == {"SIMULATOR", "IDP_DOCA_HISTORICAL"}
