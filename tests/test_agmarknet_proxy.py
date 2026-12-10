import asyncio
import time
from dataclasses import replace

import httpx
import pytest
from fastapi import HTTPException
from starlette.responses import Response

import pricepath.api as api


class FakeResponse:
    def __init__(self, payload):
        self._payload = payload

    def raise_for_status(self):
        return None

    def json(self):
        return self._payload


def test_rythu_bazaar_proxy_auth_cache_and_stale_fallback(monkeypatch):
    monkeypatch.setattr(
        api,
        "settings",
        replace(api.settings, ai_explain_bridge_token="test-bridge-token"),
    )
    monkeypatch.setattr(api, "_RYTHU_BAZAAR_CACHE", None)
    monkeypatch.setattr(api, "_RYTHU_BAZAAR_CACHE_AT", 0.0)

    with pytest.raises(HTTPException) as unauthorised:
        asyncio.run(
            api.market_prices_rythu_bazaar(
                Response(), x_pricepath_ai_bridge_token=None
            )
        )
    assert unauthorised.value.status_code == 401

    calls = []
    payload = {
        "records": [
            {
                "district": "Hyderabad",
                "market": "Saroornagar,RBZ",
                "commodity": "Tomato",
                "arrival_date": "10/12/2026",
                "min_price": "3000",
                "max_price": "5000",
                "modal_price": "4200",
            }
        ],
        "updated_date": "2026-12-10T07:00:53Z",
        "total": 1,
    }

    class SuccessfulClient:
        def __init__(self, **_kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *_args):
            return False

        async def get(self, url, **kwargs):
            calls.append((url, kwargs))
            return FakeResponse(payload)

    monkeypatch.setattr(api.httpx, "AsyncClient", SuccessfulClient)
    fresh = asyncio.run(
        api.market_prices_rythu_bazaar(
            Response(),
            refresh=True,
            x_pricepath_ai_bridge_token="test-bridge-token",
        )
    )
    assert fresh["status"] == "ok"
    assert fresh["records"][0]["commodity"] == "Tomato"
    assert calls[0][1]["params"]["filters[state.keyword]"] == "Telangana"
    assert "api-key" in calls[0][1]["params"]

    cached = asyncio.run(
        api.market_prices_rythu_bazaar(
            Response(),
            refresh=False,
            x_pricepath_ai_bridge_token="test-bridge-token",
        )
    )
    assert cached["cache_status"] == "hit"
    assert len(calls) == 1

    monkeypatch.setattr(api, "_RYTHU_BAZAAR_CACHE_AT", time.monotonic() - 1800)

    class OfflineClient(SuccessfulClient):
        async def get(self, _url, **_kwargs):
            raise httpx.ConnectError("upstream connection refused")

    monkeypatch.setattr(api.httpx, "AsyncClient", OfflineClient)
    stale = asyncio.run(
        api.market_prices_rythu_bazaar(
            Response(),
            refresh=True,
            x_pricepath_ai_bridge_token="test-bridge-token",
        )
    )
    assert stale["status"] == "stale"
    assert stale["records"][0]["commodity"] == "Tomato"
    assert "original report date" in stale["stale_reason"]


def test_rythu_bazaar_proxy_returns_502_without_a_last_good_report(monkeypatch):
    monkeypatch.setattr(
        api,
        "settings",
        replace(api.settings, ai_explain_bridge_token="test-bridge-token"),
    )
    monkeypatch.setattr(api, "_RYTHU_BAZAAR_CACHE", None)
    monkeypatch.setattr(api, "_RYTHU_BAZAAR_CACHE_AT", 0.0)

    class OfflineClient:
        def __init__(self, **_kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *_args):
            return False

        async def get(self, *_args, **_kwargs):
            raise httpx.ConnectError("upstream connection refused")

    monkeypatch.setattr(api.httpx, "AsyncClient", OfflineClient)
    with pytest.raises(HTTPException) as unavailable:
        asyncio.run(
            api.market_prices_rythu_bazaar(
                Response(),
                refresh=True,
                x_pricepath_ai_bridge_token="test-bridge-token",
            )
        )
    assert unavailable.value.status_code == 502
