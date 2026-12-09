from types import SimpleNamespace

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


def test_openai_responses_api_uses_only_supplied_evidence(monkeypatch):
    monkeypatch.setattr(
        explainer,
        "settings",
        SimpleNamespace(
            openai_api_key="test-secret",
            openai_model="gpt-5.4-mini",
            openai_base_url="https://api.openai.com/v1",
            openai_timeout_seconds=25,
            ollama_enabled=False,
        ),
    )
    captured = {}

    class FakeResponse:
        def raise_for_status(self):
            return None

        def json(self):
            return {
                "output": [{
                    "type": "message",
                    "content": [{
                        "type": "output_text",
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

    assert result["mode"] == "openai"
    assert "do not prove why" in result["explanation"]
    assert captured["url"] == "https://api.openai.com/v1/responses"
    assert captured["headers"]["Authorization"] == "Bearer test-secret"
    assert captured["body"]["model"] == "gpt-5.4-mini"
    assert "Why are onion prices increasing?" in captured["body"]["input"]
    assert captured["body"]["store"] is False


def test_no_openai_key_returns_clearly_labelled_factual_fallback(monkeypatch):
    monkeypatch.setattr(
        explainer,
        "settings",
        SimpleNamespace(openai_api_key="", ollama_enabled=False),
    )
    result = explainer.explain_with_ai({
        "commodity": "Tomato",
        "absolute_change": 0,
        "percentage_change": 0,
        "earliest_date": "2026-12-01",
        "latest_date": "2026-12-08",
    })
    assert result["mode"] == "deterministic_fallback"
    assert "show what changed, but not why" in result["explanation"]
    assert "not a generated AI answer" in result["fallback_reason"]
