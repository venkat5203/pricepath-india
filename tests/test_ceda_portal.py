from types import SimpleNamespace

import pytest

from pricepath.sources.ceda_portal import CedaPortalSource


class FakeResponse:
    def __init__(self, payload, status_code=200):
        self.payload = payload
        self.status_code = status_code

    def raise_for_status(self):
        if self.status_code >= 400:
            raise RuntimeError(f"HTTP {self.status_code}")

    def json(self):
        return self.payload


class FakeSession:
    def __init__(self):
        self.headers = {}
        self.posts = []
        self.gets = []

    def get(self, url, params=None, timeout=None):
        self.gets.append((url, params))
        if url.endswith("/agmarknet/commodities"):
            return FakeResponse({"output": {"commodities": [
                {"commodity_id": 19, "commodity_name": "Onion"},
                {"commodity_id": 20, "commodity_name": "Tomato"},
                {"commodity_id": 21, "commodity_name": "Potato"},
                {"commodity_id": 22, "commodity_name": "Rice"},
            ]}})
        if url.endswith("/agmarknet/geographies"):
            if params:
                return FakeResponse({"geographies": []})
            return FakeResponse({"output": {"geographies": [
                {
                    "census_state_id": 36,
                    "census_state_name": "Telangana",
                    "census_district_id": 601,
                    "census_district_name": "Hyderabad",
                },
                {
                    "census_state_id": 36,
                    "census_state_name": "Telangana",
                    "census_district_id": 602,
                    "census_district_name": "Rangareddy",
                },
            ]}})
        raise AssertionError(url)

    def post(self, url, json=None, timeout=None):
        self.posts.append((url, json))
        if url.endswith("/agmarknet/prices"):
            if json["commodity_id"] != 19:
                return FakeResponse({"data": []})
            return FakeResponse({"data": [{
                "date": "2026-12-08",
                "commodity_id": 19,
                "census_state_id": 36,
                "census_district_id": 601,
                "market_id": 0,
                "min_price": 4100,
                "max_price": 4700,
                "modal_price": 4400,
            }]})
        if url.endswith("/agmarknet/quantities"):
            if json["commodity_id"] != 19:
                return FakeResponse({"data": []})
            return FakeResponse({"data": [{
                "date": "2026-12-08",
                "commodity_id": 19,
                "census_state_id": 36,
                "census_district_id": 601,
                "market_id": 0,
                "quantity": 125,
            }]})
        raise AssertionError(url)


def test_ceda_catalogue_is_cached_between_source_clients(monkeypatch):
    import pricepath.sources.ceda_portal as module

    monkeypatch.setattr(module, "settings", SimpleNamespace(
        ceda_commodities=("Onion", "Tomato", "Potato", "Rice"),
    ))
    CedaPortalSource._catalogue_cache.clear()
    first = CedaPortalSource(api_key="test-key", base_url="https://cache.example/v1")
    first.session = FakeSession()
    first_catalogues = first._catalogues("Telangana")

    second = CedaPortalSource(api_key="test-key", base_url="https://cache.example/v1")
    second.session = FakeSession()
    second_catalogues = second._catalogues("Telangana")

    assert first_catalogues == second_catalogues
    assert len(first.session.gets) == 2
    assert second.session.gets == []


def test_current_ceda_api_uses_bearer_key_and_district_level_requests(monkeypatch):
    import pricepath.sources.ceda_portal as module
    CedaPortalSource._catalogue_cache.clear()

    monkeypatch.setattr(module, "settings", SimpleNamespace(
        ceda_commodities=("Onion", "Tomato", "Potato", "Rice"),
        ceda_lookback_days=365,
    ))
    source = CedaPortalSource(
        api_key="test-key",
        base_url="https://example.test/v1",
    )
    auth_header = source.session.headers["Authorization"]
    source.session = FakeSession()

    records = source.fetch_prices(
        state_name="Telangana",
        start_date=__import__("datetime").date(2026, 1, 1),
        end_date=__import__("datetime").date(2026, 12, 8),
    )

    assert auth_header == "Bearer test-key"
    geography_queries = [
        params for url, params in source.session.gets
        if url.endswith("/agmarknet/geographies")
    ]
    assert geography_queries == [None]
    onion = next(record for record in records if record["commodity"] == "Onion")
    assert len(records) == 1
    assert onion["source"] == "CEDA_AGMARKNET_V1"
    assert onion["price_value"] == 4400
    assert onion["base_unit"] == "source_price_unit"
    assert onion["market_level"] == "district_aggregate"
    assert onion["geography"] == "Telangana, Hyderabad"
    url, payload = source.session.posts[0]
    assert url.endswith("/agmarknet/prices")
    assert payload["district_id"] == [601, 602]
    assert payload["from_date"] == "2026-01-01"
    assert payload["to_date"] == "2026-12-08"


def test_current_ceda_api_keeps_arrival_quantity_separate_and_unconverted(monkeypatch):
    import pricepath.sources.ceda_portal as module
    CedaPortalSource._catalogue_cache.clear()

    monkeypatch.setattr(module, "settings", SimpleNamespace(
        ceda_commodities=("Onion", "Tomato", "Potato", "Rice"),
        ceda_lookback_days=365,
    ))
    source = CedaPortalSource(api_key="test-key", base_url="https://example.test/v1")
    source.session = FakeSession()

    records = source.fetch_quantities(state_name="Telangana")
    geography_queries = [
        params for url, params in source.session.gets
        if url.endswith("/agmarknet/geographies")
    ]
    assert geography_queries == [None]
    onion = next(record for record in records if record["commodity"] == "Onion")

    assert len(records) == 1
    assert onion["quantity_value"] == 125
    assert onion["source_unit"] == "CEDA API quantity (published unit; not exposed in response)"
    assert onion["market_level"] == "district_aggregate"
    assert onion["metadata"]["quantity_unit_verified"] is False
    assert source.session.posts[0][1]["from_date"]


@pytest.mark.parametrize(
    "payload",
    [
        {"output": [{"commodity_id": 19, "commodity_name": "Onion"}]},
        {"output": {"commodities": [{"commodity_id": 19, "commodity_name": "Onion"}]}},
        {"output": '{"commodities":[{"commodity_id":19,"commodity_name":"Onion"}]}'},
        {"commodities": [{"commodity_id": 19, "commodity_name": "Onion"}]},
    ],
)
def test_ceda_data_parser_unwraps_gateway_output(payload):
    assert CedaPortalSource._data(payload, "commodities") == [
        {"commodity_id": 19, "commodity_name": "Onion"}
    ]


def test_current_ceda_api_requires_a_key():
    with pytest.raises(ValueError, match="CEDA_API_KEY"):
        CedaPortalSource(api_key="", base_url="https://example.test/v1")
