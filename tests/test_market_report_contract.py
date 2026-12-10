from pricepath.api import ExternalExplainRequest
from pricepath.services.explainer import deterministic_explanation


def test_agmarknet_rythu_bazaar_source_kind_is_accepted():
    payload = ExternalExplainRequest(
        source_kind="agmarknet-rbz",
        commodity="Tomato",
        geography="Vanasthalipuram Rythu Bazaar, Ranga Reddy, Telangana, India",
        latest_price=20.0,
        base_unit="kg",
        report_date="2026-12-10",
        source="Government Open Data Platform / AGMARKNET",
        context=(
            "Government Rythu Bazaar market report. Source reports rupees per quintal; "
            "PRICEPATH divides by 100 to show rupees per kg."
        ),
        price_range_low=15.0,
        price_range_high=25.0,
        question="What does this market price mean?",
    )
    assert payload.source_kind == "agmarknet-rbz"
    assert payload.latest_price == 20.0
    assert payload.base_unit == "kg"


def test_nationwide_agmarknet_source_kind_is_accepted():
    payload = ExternalExplainRequest(
        source_kind="agmarknet-market",
        commodity="Onion",
        geography="Bengaluru APMC, Bengaluru, Karnataka, India",
        latest_price=40.0,
        base_unit="kg",
        report_date="2026-12-10",
        source="Government Open Data Platform / AGMARKNET",
        context="Karnataka market-reported modal rate; converted from INR per quintal.",
        price_range_low=35.0,
        price_range_high=45.0,
        question="What is the local market price?",
    )
    assert payload.source_kind == "agmarknet-market"
    assert payload.geography.endswith("Karnataka, India")


def test_hood_vegetable_source_kind_is_accepted():
    payload = ExternalExplainRequest(
        source_kind="hood-vegetable",
        commodity="Tomato",
        geography="Hyderabad, Telangana, India",
        latest_price=42.0,
        base_unit="kg",
        report_date="2026-12-10",
        source="Hood local shop listings",
        context="Participating retailers' typical listed price.",
        price_range_low=35.0,
        price_range_high=50.0,
        shop_count=4,
        question="What does this price mean?",
    )
    assert payload.source_kind == "hood-vegetable"


def test_market_fallback_labels_rate_as_market_report_not_stall_price():
    result = deterministic_explanation(
        {
            "commodity": "Tomato",
            "geography": "Vanasthalipuram Rythu Bazaar, Ranga Reddy",
            "base_unit": "kg",
            "latest_price": 20.0,
            "latest_date": "2026-12-10",
            "observation_age_days": 0,
            "source_kind": "agmarknet-rbz",
            "price_range_low": 15.0,
            "price_range_high": 25.0,
            "source_context": (
                "The source reports rupees per quintal; PRICEPATH converts the value to rupees per kg. "
                "This is a market reference, not a guaranteed price at every stall."
            ),
        },
        "What does this rate mean?",
    )
    assert "government-reported market modal rate" in result
    assert "not a guaranteed retail-shop price" in result
    assert "rupees per kg" in result
    assert "do not confirm" in result


def test_local_vegetable_fallback_distinguishes_shop_snapshot():
    result = deterministic_explanation(
        {
            "commodity": "Tomato",
            "geography": "Hyderabad",
            "base_unit": "kg",
            "latest_price": 42.0,
            "latest_date": "2026-12-10",
            "observation_age_days": 0,
            "source_kind": "hood-vegetable",
            "price_range_low": 35.0,
            "price_range_high": 50.0,
            "shop_count": 4,
            "source_context": "Hood participating shop listings.",
        },
        "How should I read this?",
    )
    assert "retailer-listing snapshot" in result
    assert "not a historical price series" in result


def test_nationwide_market_fallback_labels_apmc_quote_as_market_not_retail():
    result = deterministic_explanation(
        {
            "commodity": "Onion",
            "geography": "Bengaluru APMC, Bengaluru, Karnataka, India",
            "base_unit": "kg",
            "latest_price": 40.0,
            "latest_date": "2026-12-10",
            "observation_age_days": 0,
            "source_kind": "agmarknet-market",
            "price_range_low": 35.0,
            "price_range_high": 45.0,
            "source_context": "Government-reported market rate from Bengaluru APMC.",
        },
        "What is the price today?",
    )
    assert "government-reported market modal rate" in result
    assert "not a guaranteed retail-shop price" in result
    assert "Reported market rates range" in result


def test_nationwide_market_fallback_labels_apmc_quote_as_market_not_retail():
    result = deterministic_explanation(
        {
            "commodity": "Onion",
            "geography": "Bengaluru APMC, Bengaluru, Karnataka, India",
            "base_unit": "kg",
            "latest_price": 40.0,
            "latest_date": "2026-12-10",
            "observation_age_days": 0,
            "source_kind": "agmarknet-market",
            "price_range_low": 35.0,
            "price_range_high": 45.0,
            "source_context": "Government-reported market rate from Bengaluru APMC.",
        },
        "What is the price today?",
    )
    assert "government-reported market modal rate" in result
    assert "not a guaranteed retail-shop price" in result
    assert "Reported market rates range" in result


def test_nationwide_market_fallback_labels_apmc_quote_as_market_not_retail():
    result = deterministic_explanation(
        {
            "commodity": "Onion",
            "geography": "Bengaluru APMC, Bengaluru, Karnataka, India",
            "base_unit": "kg",
            "latest_price": 40.0,
            "latest_date": "2026-12-10",
            "observation_age_days": 0,
            "source_kind": "agmarknet-market",
            "price_range_low": 35.0,
            "price_range_high": 45.0,
            "source_context": "Government-reported market rate from Bengaluru APMC.",
        },
        "What is the price today?",
    )
    assert "government-reported market modal rate" in result
    assert "not a guaranteed retail-shop price" in result
    assert "Reported market rates range" in result


def test_nationwide_market_fallback_labels_apmc_quote_as_market_not_retail():
    result = deterministic_explanation(
        {
            "commodity": "Onion",
            "geography": "Bengaluru APMC, Bengaluru, Karnataka, India",
            "base_unit": "kg",
            "latest_price": 40.0,
            "latest_date": "2026-12-10",
            "observation_age_days": 0,
            "source_kind": "agmarknet-market",
            "price_range_low": 35.0,
            "price_range_high": 45.0,
            "source_context": "Government-reported market rate from Bengaluru APMC.",
        },
        "What is the price today?",
    )
    assert "government-reported market modal rate" in result
    assert "not a guaranteed retail-shop price" in result
    assert "Reported market rates range" in result
