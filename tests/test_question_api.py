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
    monkeypatch.setattr(api, "settings", SimpleNamespace(gemini_api_key="", ollama_enabled=False))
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
    monkeypatch.setattr(api, "settings", SimpleNamespace(gemini_api_key="", ollama_enabled=False))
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


def test_question_explainer_honours_exact_source_and_unit(monkeypatch):
    monkeypatch.setattr(api, "_ask_requests", {})
    monkeypatch.setattr(api, "_ask_rate_lock", Lock())
    national = _summary("India")
    national["source"] = "DOCA_PRICE_MONITORING"
    national["base_unit"] = "kg"
    second = {
        **national,
        "source": "OTHER_SOURCE",
        "base_unit": "quintal",
        "latest_price": 5500.0,
    }
    monkeypatch.setattr(api, "series_summaries", lambda source_mode: [national, second])
    monkeypatch.setattr(api, "fetch_all", lambda query, params=(): [])
    frame = pd.DataFrame([
        {"source": "DOCA_PRICE_MONITORING", "price_type": "retail", "base_unit": "kg",
         "observed_date": pd.Timestamp("2026-12-07"), "price_value": 50.0},
        {"source": "DOCA_PRICE_MONITORING", "price_type": "retail", "base_unit": "kg",
         "observed_date": pd.Timestamp("2026-12-08"), "price_value": 55.0},
    ])
    monkeypatch.setattr(api, "load_prices", lambda **kwargs: frame.copy())
    monkeypatch.setattr(api, "explain_with_ai", lambda evidence, question: {
        "mode": "deterministic_fallback", "explanation": "Exact evidence."
    })

    result = api.analytics_explain(
        _request(),
        commodity="Onion",
        geography="India",
        data_source="DOCA_PRICE_MONITORING",
        base_unit="kg",
        expected_latest_date="2026-12-08",
        expected_previous_date="2026-12-07",
    )

    assert result["evidence"]["source"] == "DOCA_PRICE_MONITORING"
    assert result["evidence"]["base_unit"] == "kg"
    assert result["evidence"]["recent_comparison"]["previous_date"] == "2026-12-07"


def test_question_explainer_rejects_outdated_card_comparison(monkeypatch):
    monkeypatch.setattr(api, "_ask_requests", {})
    monkeypatch.setattr(api, "_ask_rate_lock", Lock())
    summary = _summary("India")
    summary["latest_date"] = "2026-12-08"
    monkeypatch.setattr(api, "series_summaries", lambda source_mode: [summary])
    monkeypatch.setattr(api, "fetch_all", lambda query, params=(): [])
    frame = pd.DataFrame([
        {"source": "DOCA_PRICE_MONITORING", "price_type": "retail", "base_unit": "kg",
         "observed_date": pd.Timestamp("2026-12-06"), "price_value": 50.0},
        {"source": "DOCA_PRICE_MONITORING", "price_type": "retail", "base_unit": "kg",
         "observed_date": pd.Timestamp("2026-12-08"), "price_value": 55.0},
    ])
    monkeypatch.setattr(api, "load_prices", lambda **kwargs: frame.copy())
    called = []
    monkeypatch.setattr(api, "explain_with_ai", lambda *args: called.append(args))

    result = api.analytics_explain(
        _request(),
        commodity="Onion",
        geography="India",
        expected_latest_date="2026-12-08",
        expected_previous_date="2026-12-07",
    )

    assert result["mode"] == "no_data"
    assert "exact report dates" in result["explanation"]
    assert called == []


def test_external_explanation_bridge_requires_server_token(monkeypatch):
    monkeypatch.setattr(api, "settings", SimpleNamespace(ai_explain_bridge_token="bridge-secret"))
    payload = api.ExternalExplainRequest(
        source_kind="hood",
        commodity="Chicken curry cut",
        geography="Hyderabad",
        latest_price=300,
        base_unit="kg",
        report_date="2026-12-09",
        source="Hood",
        context="Retail shop price snapshot.",
        question="Why is this costly?",
    )
    try:
        api.analytics_explain_external(payload, _request(), "wrong-token")
        assert False, "Expected the unauthenticated bridge request to be rejected."
    except Exception as exc:
        assert getattr(exc, "status_code", None) == 401


def test_external_explanation_bridge_passes_validated_shop_evidence(monkeypatch):
    monkeypatch.setattr(api, "_ask_requests", {})
    monkeypatch.setattr(api, "_ask_rate_lock", Lock())
    monkeypatch.setattr(api, "settings", SimpleNamespace(ai_explain_bridge_token="bridge-secret"))
    captured = {}

    def fake_explain(evidence, question):
        captured["evidence"] = evidence
        captured["question"] = question
        return {"mode": "deterministic_fallback", "explanation": "Verified shop snapshot."}

    monkeypatch.setattr(api, "explain_with_ai", fake_explain)
    payload = api.ExternalExplainRequest(
        source_kind="hood",
        commodity="Chicken curry cut",
        geography="Hyderabad",
        latest_price=300,
        base_unit="kg",
        report_date="2026-12-09",
        source="Hood",
        context="Retailer-listed snapshot, not a historical series.",
        price_range_low=240,
        price_range_high=400,
        shop_count=24,
        question="What can I do?",
    )

    result = api.analytics_explain_external(payload, _request(), "bridge-secret")

    assert result["mode"] == "deterministic_fallback"
    assert result["ai_available"] is False
    assert captured["question"] == "What can I do?"
    assert captured["evidence"]["latest_price"] == 300
    assert captured["evidence"]["price_range_low"] == 240
    assert captured["evidence"]["shop_count"] == 24



def test_wholesale_signal_uses_the_exact_card_dates_not_newest_two_rows(monkeypatch):
    monkeypatch.setattr(api, "_ask_requests", {})
    monkeypatch.setattr(api, "_ask_rate_lock", Lock())
    summary = _summary("India")
    summary["latest_date"] = "2026-12-09"
    monkeypatch.setattr(api, "series_summaries", lambda source_mode: [summary])
    monkeypatch.setattr(api, "fetch_all", lambda query, params=(): [])
    frame = pd.DataFrame([
        {"source": "DOCA_PRICE_MONITORING", "price_type": "retail", "base_unit": "kg",
         "observed_date": pd.Timestamp("2026-12-02"), "price_value": 50.0},
        {"source": "DOCA_PRICE_MONITORING", "price_type": "retail", "base_unit": "kg",
         "observed_date": pd.Timestamp("2026-12-08"), "price_value": 53.0},
        {"source": "DOCA_PRICE_MONITORING", "price_type": "retail", "base_unit": "kg",
         "observed_date": pd.Timestamp("2026-12-09"), "price_value": 55.0},
        {"source": "DOCA_PRICE_MONITORING", "price_type": "wholesale", "base_unit": "kg",
         "observed_date": pd.Timestamp("2026-12-02"), "price_value": 40.0},
        {"source": "DOCA_PRICE_MONITORING", "price_type": "wholesale", "base_unit": "kg",
         "observed_date": pd.Timestamp("2026-12-08"), "price_value": 44.0},
        {"source": "DOCA_PRICE_MONITORING", "price_type": "wholesale", "base_unit": "kg",
         "observed_date": pd.Timestamp("2026-12-09"), "price_value": 46.0},
    ])
    monkeypatch.setattr(api, "load_prices", lambda **kwargs: frame.copy())
    monkeypatch.setattr(api, "explain_with_ai", lambda evidence, question: {
        "mode": "deterministic_fallback", "explanation": "Evidence summary."
    })

    result = api.analytics_explain(
        _request(),
        commodity="Onion",
        geography="India",
        expected_latest_date="2026-12-09",
        expected_previous_date="2026-12-02",
    )

    retail = result["evidence"]["recent_comparison"]
    wholesale = result["evidence"]["comparable_signals"][0]["recent_comparison"]
    assert retail["previous_date"] == wholesale["previous_date"] == "2026-12-02"
    assert retail["latest_date"] == wholesale["latest_date"] == "2026-12-09"
    assert wholesale["previous_price"] == 40.0
    assert wholesale["latest_price"] == 46.0
    assert wholesale["percentage_change"] == 15.0


def test_question_endpoint_requires_the_bridge_token_when_configured(monkeypatch):
    from fastapi import HTTPException

    monkeypatch.setattr(api, "settings", SimpleNamespace(ai_explain_bridge_token="bridge-secret"))

    try:
        api.analytics_explain(
            _request(),
            commodity="Onion",
            geography="India",
            question="Why did onion prices change?",
            x_pricepath_ai_bridge_token="wrong-token",
        )
        assert False, "Expected the unauthenticated request to be rejected."
    except HTTPException as exc:
        assert exc.status_code == 401
