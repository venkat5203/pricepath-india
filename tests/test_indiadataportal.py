from __future__ import annotations

from pricepath.sources.indiadataportal import IndiaDataPortalSource, RESOURCE_IDS


def test_idp_retail_normalizes_doca_units_and_metadata():
    row = {
        "Date": "2022-03-01",
        "State Name": "Telangana",
        "State Code": "36",
        "Commodity": "Onion",
        "Price": "30.50",
    }
    result = IndiaDataPortalSource.normalize_row(row, "retail", RESOURCE_IDS["retail"], "Rs/Kg")
    assert result is not None
    assert result["price_type"] == "retail"
    assert result["price_value"] == 30.5
    assert result["base_unit"] == "kg"
    assert result["quality_status"] == "valid"
    assert result["metadata"]["unit_mapping_verified"] is False
    assert result["metadata"]["unit_mapping_status"] == "provisional_source_field_metadata"
    assert "provisional" in result["quality_notes"].lower()


def test_idp_wholesale_uses_canonical_price_type_for_pairing():
    row = {
        "date": "01/03/2022",
        "state_name": "Telangana",
        "state_code": "36",
        "commodity": "Onion",
        "price": 22,
    }
    result = IndiaDataPortalSource.normalize_row(row, "wholesale_state", RESOURCE_IDS["wholesale_state"], "Rs/Qtl.")
    assert result is not None
    assert result["price_type"] == "wholesale"
    assert result["source"] == "IDP_DOCA_HISTORICAL"
    assert result["price_value"] == 0.22
    assert result["source_unit"] == "100 kg"


def test_idp_normalizes_nonstandard_doca_units_to_per_kg():
    row = {
        "Date": "2022-03-01", "State Name": "Telangana", "State Code": "36",
        "Commodity": "Butter (Pasteurised)", "Price": 62.0,
    }
    result = IndiaDataPortalSource.normalize_row(row, "retail", RESOURCE_IDS["retail"], "Rs/Kg")
    assert result is not None
    assert result["base_unit"] == "unit_unverified"
    assert result["quality_status"] == "unit_unverified"


def test_unknown_doca_commodity_is_kept_but_marked_unverified():
    row = {
        "Date": "2022-03-01", "State Name": "Telangana", "State Code": "36",
        "Commodity": "New Test Commodity", "Price": 62.0,
    }
    result = IndiaDataPortalSource.normalize_row(row, "retail", RESOURCE_IDS["retail"], "Rs/Kg")
    assert result is not None
    assert result["quality_status"] == "unit_unverified"
    assert result["base_unit"] == "unit_unverified"


def test_invalid_price_or_date_is_rejected():
    row = {"Date": "not a date", "State Name": "Telangana", "Commodity": "Onion", "Price": 20}
    assert IndiaDataPortalSource.normalize_row(row, "retail", RESOURCE_IDS["retail"], "Rs/Kg") is None


def test_idp_date_parser_preserves_iso_year_month_day_order():
    row = {
        "Date": "2015-01-02",
        "State Name": "Telangana",
        "State Code": "36",
        "Commodity": "Onion",
        "Price": "30.50",
    }
    result = IndiaDataPortalSource.normalize_row(row, "retail", RESOURCE_IDS["retail"], "Rs/Kg")
    assert result is not None
    assert result["observed_date"] == "2015-01-02"


def test_idp_date_parser_preserves_day_first_dates():
    row = {
        "Date": "02/01/2015",
        "State Name": "Telangana",
        "State Code": "36",
        "Commodity": "Onion",
        "Price": "30.50",
    }
    result = IndiaDataPortalSource.normalize_row(row, "retail", RESOURCE_IDS["retail"], "Rs/Kg")
    assert result is not None
    assert result["observed_date"] == "2015-01-02"


def test_missing_or_conflicting_historical_field_unit_fails_closed():
    row = {"date":"2022-03-01", "state_name":"Telangana", "commodity":"Onion", "price":2200}
    for unit in (None, "Rs/Kg"):
        result = IndiaDataPortalSource.normalize_row(row, "wholesale_state", RESOURCE_IDS["wholesale_state"], unit)
        assert result["quality_status"] == "unit_unverified"
