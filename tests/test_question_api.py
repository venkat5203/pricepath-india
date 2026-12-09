from datetime import date
from threading import Lock
from types import SimpleNamespace

import pandas as pd
from starlette.requests import Request

from pricepath import api


def _request():
    return Request({
        "type": "http",
        "method": "GET",
        "path": "/analytics/explain",
        "headers": [],
        "query_string": b"",
        "client": ("127.0.0.1", 12345),
        "server": ("testserver", 80),
        "scheme": "http",
    })


def _summary(geography="India"):
    return {
        "commodity": "Onion",
        "geography": geography,
        "price_type": "retail",
        "base_unit": "kg",
        "earliest_date": "2024-12-08",
        "earliest_price": 51.0,
        "latest_date": "2026-12-08",
        "latest_price": 55.0,
        "absolute_change": 4.0,
        "percentage_change": 7.84,
        "observations": 6,
        "source": "DOCA_PRICE_MONITORING",
        "is_simulated": False,
    }


def test_question_explainer_does_not_substitute_national_price_for_city(monkeypatch):
    monkeypatch.setattr(api, "_ask_requests", {})
    monkeypatch.setattr(api, "_ask_rate_lock", Lock())
    monkeypatch.setattr(api, "series_summaries", lambda source_mode: [_summary("India")])
    monkeypatch.setattr(api, "settings", SimpleNamespace(openai_api_key="", ollama_enabled=False))
    called = []
    monkeypatch.setattr(api, "explain_with_ai", lambda *args: called.append(args))

    result = api.analytics_explain(
        _request(),
        commodity="Onion",
        geography="Hyderabad",
        question="Why are onions expensive in Hyderabad?",
    )

    assert result["mode"] == "no_data"
    assert result["evidence"] is None
    assert "will not replace a local price with a national average" in result["explanation"]
    assert result["ai_available"] is False
    assert called == []


def test_question_explainer_builds_latest_observation_comparison(monkeypatch):
    monkeypatch.setattr(api, "_ask_requests", {})
    monkeypatch.setattr(api, "_ask_rate_lock", Lock())
    monkeypatch.setattr(api, "series_summaries", lambda source_mode: [_summary("India")])
    monkeypatch.setattr(api, "fetch_all", lambda query, params=(): [])
    frame = pd.DataFrame([
        {
            "source": "DOCA_PRICE_MONITORING",
            "price_type": "retail",
            "base_unit": "kg",
            "observed_date": pd.Timestamp("2026-12-07"),
            "price_value": 50.0,
        },
        {
            "source": "DOCA_PRICE_MONITORING",
            "price_type": "retail",
            "base_unit": "kg",
            "observed_date": pd.Timestamp("2026-12-08"),
            "price_value": 55.0,
        },
    ])
    monkeypatch.setattr(api, "load_prices", lambda **kwargs: frame.copy())
    captured = {}
    def fake_explain(evidence, question):
        captured["evidence"] = evidence
        captured["question"] = question
        return {"mode": "deterministic_fallback", "explanation": "Evidence summary."}
    monkeypatch.setattr(api, "explain_with_ai", fake_explain)

    result = api.analytics_explain(
        _request(),
        commodity="Onion",
        geography="India",
        question="Why did onion prices change?",
    )

    recent = result["evidence"]["recent_comparison"]
    assert recent["previous_date"] == "2026-12-07"
    assert recent["latest_date"] == "2026-12-08"
    assert recent["previous_price"] == 50.0
    assert recent["latest_price"] == 55.0
    assert recent["absolute_change"] == 5.0
    assert recent["percentage_change"] == 10.0
    assert captured["question"] == "Why did onion prices change?"
    assert result["ai_available"] is False


def test_question_explainer_honours_selected_wholesale_market_level(monkeypatch):
    monkeypatch.setattr(api, "_ask_requests", {})
    monkeypatch.setattr(api, "_ask_rate_lock", Lock())
    retail = _summary("India")
    wholesale = {
        **_summary("India"),
        "price_type": "wholesale",
        "earliest_price": 40.0,
        "latest_price": 45.0,
        "absolute_change": 5.0,
        "percentage_change": 12.5,
    }
    monkeypatch.setattr(
        api,
        "series_summaries",
        lambda source_mode: [retail, wholesale],
    )
    monkeypatch.setattr(api, "fetch_all", lambda query, params=(): [])
    frame = pd.DataFrame([
        {"source": "DOCA_PRICE_MONITORING", "price_type": "retail", "base_unit": "kg",
         "observed_date": pd.Timestamp("2026-12-07"), "price_value": 51.0},
        {"source": "DOCA_PRICE_MONITORING", "price_type": "retail", "base_unit": "kg",
         "observed_date": pd.Timestamp("2026-12-08"), "price_value": 54.0},
        {"source": "DOCA_PRICE_MONITORING", "price_type": "wholesale", "base_unit": "kg",
         "observed_date": pd.Timestamp("2026-12-07"), "price_value": 40.0},
        {"source": "DOCA_PRICE_MONITORING", "price_type": "wholesale", "base_unit": "kg",
         "observed_date": pd.Timestamp("2026-12-08"), "price_value": 45.0},
    ])

    def load_matching_prices(source_mode, commodity=None, geography=None, price_type=None):
        result = frame.copy()
        if price_type:
            result = result[result["price_type"] == price_type]
        return result

    monkeypatch.setattr(api, "load_prices", load_matching_prices)
    monkeypatch.setattr(api, "settings", SimpleNamespace(openai_api_key="", ollama_enabled=False))
    monkeypatch.setattr(
        api,
        "explain_with_ai",
        lambda evidence, question: {"mode": "deterministic_fallback", "explanation": "Evidence summary."},
    )

    result = api.analytics_explain(
        _request(),
        commodity="Onion",
        geography="India",
        price_type="wholesale",
        question="Why did the wholesale onion price change?",
    )

    assert result["evidence"]["market_level"] == "wholesale"
    comparison = result["evidence"]["recent_comparison"]
    assert comparison["previous_price"] == 40.0
    assert comparison["latest_price"] == 45.0
    assert comparison["percentage_change"] == 12.5
