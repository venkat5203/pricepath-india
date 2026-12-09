from types import SimpleNamespace

import requests

import pricepath.services.explainer as explainer


def test_stale_observation_is_not_presented_as_current_cause():
    text = explainer.deterministic_explanation({
        "commodity": "Onion",
        "absolute_change": 12.0,
        "percentage_change": 20.0,
        "base_unit": "kg",
        "earliest_date": "2025-10-01",
        "latest_date": "2025-10-30",
        "observation_age_days": 405,
    })
    assert "increased" in text
    assert "405 days old" in text
    assert "cannot reliably explain today's shop price" in text


def test_gemini_interactions_api_uses_only_supplied_evidence(monkeypatch):
    monkeypatch.setattr(
        explainer,
        "settings",
        SimpleNamespace(
            gemini_api_key="test-secret",
            gemini_model="gemini-3.5-flash-lite",
            gemini_base_url="https://generativelanguage.googleapis.com/v1beta",
            gemini_timeout_seconds=25,
            ollama_enabled=False,
        ),
    )
    captured = {}

    class FakeResponse:
        def raise_for_status(self):
            return None

        def json(self):
            return {
                "steps": [{
                    "type": "model_output",
                    "content": [{
                        "type": "text",
                        "text": "Onion prices rose in the reported period. The available records do not prove why.",
                    }],
                }]
            }

    def fake_post(url, headers, json, timeout):
        captured.update({"url": url, "headers": headers, "body": json, "timeout": timeout})
        return FakeResponse()

    monkeypatch.setattr(explainer.requests, "post", fake_post)
    result = explainer.explain_with_ai(
        {
            "commodity": "Onion",
            "percentage_change": 20.0,
            "observation_age_days": 2,
        },
        "Why are onion prices increasing?",
    )

    assert result["mode"] == "gemini"
    assert "do not prove why" in result["explanation"]
    assert captured["url"] == "https://generativelanguage.googleapis.com/v1beta/interactions"
    assert captured["headers"]["x-goog-api-key"] == "test-secret"
    assert captured["body"]["model"] == "gemini-3.5-flash-lite"
    assert "Why are onion prices increasing?" in captured["body"]["input"]
    assert captured["body"]["store"] is False


def test_no_gemini_key_returns_clearly_labelled_factual_fallback(monkeypatch):
    monkeypatch.setattr(
        explainer,
        "settings",
        SimpleNamespace(gemini_api_key="", ollama_enabled=False),
    )
    result = explainer.explain_with_ai({
        "commodity": "Tomato",
        "absolute_change": 0,
        "percentage_change": 0,
        "earliest_date": "2026-12-01",
        "latest_date": "2026-12-08",
    })
    assert result["mode"] == "deterministic_fallback"
    assert "do not confirm the exact reason" in result["explanation"]
    assert "not a generated AI answer" in result["fallback_reason"]


def test_snapshot_fallback_gives_price_limits_and_shopper_actions():
    answer = explainer.deterministic_explanation(
        {
            "commodity": "Chicken curry cut",
            "geography": "Hyderabad",
            "base_unit": "kg",
            "latest_price": 300,
            "latest_date": "2026-12-09",
            "source_kind": "hood",
            "source_context": "Retailer-listed prices, not a wholesale market rate.",
            "price_range_low": 240,
            "price_range_high": 400,
            "shop_count": 24,
        },
        "What can I do to save money?",
    )

    assert "₹300.00" in answer
    assert "₹240.00 to ₹400.00" in answer
    assert "24 shops" in answer
    assert "not a historical price series" in answer
    assert "compare the same quality" in answer
    assert "familiar alternative" in answer


def test_explanation_fallback_does_not_claim_unverified_cause():
    answer = explainer.deterministic_explanation(
        {
            "commodity": "Onion",
            "geography": "India",
            "base_unit": "kg",
            "latest_price": 49.56,
            "latest_date": "2026-12-09",
            "recent_comparison": None,
        },
        "Why did it increase?",
    )

    assert "cannot be confirmed" in answer
    assert "do not confirm the exact reason" in answer


def test_question_reaches_deterministic_fallback_without_gemini_key(monkeypatch):
    monkeypatch.setattr(
        explainer,
        "settings",
        SimpleNamespace(gemini_api_key="", ollama_enabled=False),
    )
    result = explainer.explain_with_ai(
        {
            "commodity": "Chicken curry cut",
            "geography": "Hyderabad",
            "base_unit": "kg",
            "latest_price": 300,
            "latest_date": "2026-12-09",
            "source_kind": "hood",
            "price_range_low": 240,
            "price_range_high": 400,
            "shop_count": 24,
        },
        "What can I do to save money?",
    )

    assert result["mode"] == "deterministic_fallback"
    assert "compare the same quality, cut and unit" in result["explanation"]
    assert "familiar alternative" in result["explanation"]


def test_gemini_provider_429_logs_account_error_code(monkeypatch, caplog):
    monkeypatch.setattr(
        explainer,
        "settings",
        SimpleNamespace(
            gemini_api_key="test-secret",
            gemini_model="gemini-3.5-flash-lite",
            gemini_base_url="https://generativelanguage.googleapis.com/v1beta",
            gemini_timeout_seconds=25,
            ollama_enabled=False,
        ),
    )

    class FakeResponse:
        status_code = 429

        def json(self):
            return {
                "error": {
                    "status": "RESOURCE_EXHAUSTED",
                    "code": 429,
                    "message": "Resource exhausted.",
                }
            }

        def raise_for_status(self):
            raise requests.HTTPError("429 Client Error")

    monkeypatch.setattr(explainer.requests, "post", lambda *args, **kwargs: FakeResponse())
    result = explainer.explain_with_ai({"commodity": "Onion"}, "Why did it change?")

    assert result["mode"] == "deterministic_fallback"
    assert "error_status=RESOURCE_EXHAUSTED" in caplog.text
    assert "test-secret" not in caplog.text
