import pandas as pd

from pricepath.services import weekly


def _record(record_id, commodity, price_type, observed_date, price, source="DOCA_PRICE_MONITORING",
            geography="India", market_level="national_average"):
    return {
        "id": record_id,
        "commodity": commodity,
        "geography": geography,
        "price_type": price_type,
        "base_unit": "kg",
        "source": source,
        "market_level": market_level,
        "observed_date": pd.Timestamp(observed_date),
        "price_value": price,
        "retrieved_at": "2026-12-09T08:00:00Z",
    }


def test_weekly_briefing_compares_exact_dates_and_excludes_stale_mandi_data(monkeypatch):
    frame = pd.DataFrame([
        _record(1, "Onion", "retail", "2026-12-01", 52.06),
        _record(2, "Onion", "retail", "2026-12-08", 49.80),
        _record(3, "Onion", "wholesale", "2026-12-01", 44.00),
        _record(4, "Onion", "wholesale", "2026-12-08", 42.00),
        _record(5, "Tomato", "retail", "2026-12-08", 36.11),
        _record(6, "Potato", "mandi_modal", "2025-10-30", 19.00,
                source="CEDA_AGMARKNET", geography="Telangana, Hyderabad",
                market_level="district_aggregate"),
    ])
    monkeypatch.setattr(weekly, "load_prices", lambda **kwargs: frame)
    monkeypatch.setattr(weekly, "explain_weekly_moves", lambda items: {
        "mode": "deterministic_fallback",
        "overview": "Weekly summary",
        "explanations": {item["commodity"]: "Evidence note" for item in items},
    })

    result = weekly.build_weekly_briefing(window_days=7)

    assert result["status"] == "ok"
    assert result["period_start"] == "2026-12-01"
    assert result["period_end"] == "2026-12-08"
    assert [item["commodity"] for item in result["retail_prices"]] == ["Onion", "Tomato"]
    onion = next(item for item in result["retail_prices"] if item["commodity"] == "Onion")
    assert onion["change_pct"] < 0
    assert onion["wholesale_comparison"]["previous_date"] == onion["previous_date"]
    assert onion["explanation"] == "Evidence note"
    tomato = next(item for item in result["retail_prices"] if item["commodity"] == "Tomato")
    assert tomato["change_pct"] is None
    assert result["summary"]["items_compared"] == 1
    assert result["stale_sources"][0]["source"] == "CEDA_AGMARKNET"


def test_weekly_briefing_does_not_join_different_geographies(monkeypatch):
    frame = pd.DataFrame([
        _record(1, "Rice", "retail", "2026-12-01", 50.0),
        _record(2, "Rice", "retail", "2026-12-08", 51.0),
        _record(3, "Rice", "wholesale", "2026-12-01", 40.0, geography="Telangana, Hyderabad",
                market_level="district_aggregate"),
        _record(4, "Rice", "wholesale", "2026-12-08", 41.0, geography="Telangana, Hyderabad",
                market_level="district_aggregate"),
    ])
    monkeypatch.setattr(weekly, "load_prices", lambda **kwargs: frame)
    monkeypatch.setattr(weekly, "explain_weekly_moves", lambda items: {
        "mode": "deterministic_fallback", "overview": "Summary",
        "explanations": {item["commodity"]: "No matched wholesale evidence." for item in items},
    })

    result = weekly.build_weekly_briefing(window_days=7)
    rice = result["retail_prices"][0]

    assert rice["wholesale_comparison"] is None
    assert result["top_increases"][0]["commodity"] == "Rice"


def test_weekly_briefing_route_caches_the_generated_report(monkeypatch):
    from pricepath import api

    api._weekly_brief_cache.clear()
    api._weekly_brief_cache_at.clear()
    calls = []

    def fake_build(window_days):
        calls.append(window_days)
        return {"status": "ok", "window_days": window_days}

    monkeypatch.setattr(api, "build_weekly_briefing", fake_build)

    try:
        first = api.analytics_weekly_briefing(window_days=7)
        second = api.analytics_weekly_briefing(window_days=7)
        assert first == second == {"status": "ok", "window_days": 7}
        assert calls == [7]
    finally:
        api._weekly_brief_cache.clear()
        api._weekly_brief_cache_at.clear()
