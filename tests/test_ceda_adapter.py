from datetime import date

from pricepath.sources.ceda import CedaAgmarknetSource


class FakeResponse:
    def __init__(self, payload):
        self.payload = payload

    def raise_for_status(self):
        return None

    def json(self):
        return self.payload


class FakeSession:
    def __init__(self):
        self.headers = {}
        self.posts = []

    def get(self, url, params=None, timeout=None):
        if url.endswith("/states"):
            return FakeResponse({"data": [{"census_state_id": 36, "census_state_name": "Telangana"}]})
        if url.endswith("/commodities"):
            return FakeResponse({"data": [
                {"commodity_id": 81, "commodity_disp_name": "Onion"},
                {"commodity_id": 82, "commodity_disp_name": "Broken Rice"},
                {"commodity_id": 83, "commodity_disp_name": "Rice"},
            ]})
        raise AssertionError(url)

    def post(self, url, json=None, timeout=None):
        self.posts.append((url, json))
        if url.endswith("/prices"):
            return FakeResponse({"data": [{
                "t": "2026-12-01T00:00:00Z", "p_modal": 4500,
                "p_min": 4000, "p_max": 5000,
                "market": "Test Mandi", "district": "Hyderabad", "variety": "Local"
            }]})
        if url.endswith("/quantities"):
            return FakeResponse({"data": [{
                "t": "2026-12-01T00:00:00Z", "qty": 125,
                "market": "Test Mandi", "district": "Hyderabad", "variety": "Local"
            }]})
        raise AssertionError(url)


def test_ceda_adapter_converts_public_api_field_names_and_quintal_price_to_kg():
    adapter = CedaAgmarknetSource(base_url="https://example.test/api")
    adapter.session = FakeSession()
    commodity_ids = adapter.fetch_commodity_ids(("Onion", "Rice"))
    records = adapter.fetch_prices(
        commodity_ids, state_name="Telangana",
        start_date=date(2026, 1, 1), end_date=date(2026, 12, 1)
    )
    assert len(records) == 2
    assert all(payload["chart_type"] == "map" for _, payload in adapter.session.posts)
    onion = next(row for row in records if row["commodity"] == "Onion")
    assert onion["price_value"] == 45.0
    assert onion["base_unit"] == "kg"
    assert "Test Mandi" in onion["geography"]
    assert onion["market_level"] == "mandi_market"
    assert onion["metadata"]["minimum_price_inr_per_kg"] == 40.0
    assert onion["is_simulated"] is False


def test_commodity_match_is_exact_or_unique_not_ambiguous_substring():
    adapter = CedaAgmarknetSource(base_url="https://example.test/api")
    adapter.session = FakeSession()
    found = adapter.fetch_commodity_ids(("Rice", "ri"))
    assert found["Rice"] == 83
    assert "ri" not in found


def test_ceda_arrivals_are_kept_separate_and_unit_not_guessed():
    adapter = CedaAgmarknetSource(base_url="https://example.test/api")
    adapter.session = FakeSession()
    arrivals = adapter.fetch_quantities({"Onion": 81}, state_name="Telangana",
                                        start_date=date(2026, 1, 1), end_date=date(2026, 12, 1))
    assert len(arrivals) == 1
    assert arrivals[0]["quantity_value"] == 125
    assert arrivals[0]["source_unit"] == "source-reported unit not exposed"
    assert arrivals[0]["metadata"]["unit_verified"] is False


def test_ceda_without_market_detail_is_marked_as_state_aggregate():
    class StateAggregateSession(FakeSession):
        def post(self, url, json=None, timeout=None):
            return FakeResponse({"data": [{"t": "2026-12-01", "p_modal": 3200, "state": "Telangana"}]})

    adapter = CedaAgmarknetSource(base_url="https://example.test/api")
    adapter.session = StateAggregateSession()
    records = adapter.fetch_prices({"Wheat": 55}, state_name="Telangana",
                                   start_date=date(2026, 1, 1), end_date=date(2026, 12, 1))
    assert len(records) == 1
    assert records[0]["market_level"] == "state_aggregate"
    assert records[0]["geography"] == "Telangana"


def test_ceda_date_parser_accepts_unix_millisecond_timestamps():
    assert CedaAgmarknetSource._as_date("1796083200000") == "2026-12-01"
