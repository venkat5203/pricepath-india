from __future__ import annotations

from datetime import date, datetime, timezone
from typing import Any

import pandas as pd

from pricepath.services.analytics import load_prices
from pricepath.services.explainer import explain_weekly_moves


def build_weekly_briefing(window_days: int = 7) -> dict[str, Any]:
    """Build a shopper-friendly report from the latest comparable public observations."""
    frame = load_prices(source_mode="observed")
    if frame.empty:
        return {
            "status": "no_data",
            "message": "No observed prices are available yet.",
            "retail_prices": [],
            "wholesale_prices": [],
            "top_increases": [],
            "top_decreases": [],
        }

    frame = frame.copy()
    frame["observed_date"] = pd.to_datetime(frame["observed_date"], errors="coerce")
    frame["price_value"] = pd.to_numeric(frame["price_value"], errors="coerce")
    frame = frame.dropna(subset=["observed_date", "price_value"])
    if frame.empty:
        return {
            "status": "no_data",
            "message": "The available price records could not be compared.",
            "retail_prices": [],
            "wholesale_prices": [],
            "top_increases": [],
            "top_decreases": [],
        }

    as_of = frame["observed_date"].max()
    current_window_start = as_of - pd.Timedelta(2, unit="D")
    group_keys = [
        "commodity", "geography", "price_type", "base_unit", "source", "market_level"
    ]
    current_items: list[dict[str, Any]] = []

    for _, group in frame.groupby(group_keys, dropna=False):
        group = group.sort_values(["observed_date", "id"]).drop_duplicates(
            subset=["observed_date"], keep="last"
        )
        latest = group.iloc[-1]
        latest_date = latest["observed_date"]
        # Do not place an old archive observation in the current price board.
        if latest_date < current_window_start:
            continue

        item: dict[str, Any] = {
            "commodity": str(latest["commodity"]),
            "geography": str(latest["geography"]),
            "price_type": str(latest["price_type"]),
            "base_unit": str(latest["base_unit"]),
            "market_level": str(latest["market_level"]),
            "source": str(latest["source"]),
            "latest_date": latest_date.date().isoformat(),
            "latest_price": float(latest["price_value"]),
            "retrieved_at": str(latest.get("retrieved_at") or ""),
            "previous_date": None,
            "previous_price": None,
            "change_value": None,
            "change_pct": None,
            "comparison_days": None,
            "wholesale_comparison": None,
            "explanation": "",
        }

        earlier = group[group["observed_date"] < latest_date]
        if not earlier.empty:
            previous = earlier.iloc[-1]
            gap_days = int((latest_date - previous["observed_date"]).days)
            # Accept a one-week comparison with a small allowance for non-reporting days.
            if max(5, window_days - 2) <= gap_days <= window_days + 2:
                previous_price = float(previous["price_value"])
                latest_price = float(latest["price_value"])
                change_value = latest_price - previous_price
                item.update({
                    "previous_date": previous["observed_date"].date().isoformat(),
                    "previous_price": previous_price,
                    "change_value": change_value,
                    "change_pct": (
                        change_value / previous_price * 100 if previous_price else None
                    ),
                    "comparison_days": gap_days,
                })
        current_items.append(item)

    # Pair a retail and wholesale signal only on the exact same item, geography,
    # unit, publisher and observation dates. Never join national to district data.
    wholesale_by_key = {
        (
            item["commodity"], item["geography"], item["base_unit"], item["source"],
            item["previous_date"], item["latest_date"],
        ): item
        for item in current_items
        if item["price_type"] == "wholesale" and item["previous_date"]
    }
    for item in current_items:
        if item["price_type"] != "retail" or not item["previous_date"]:
            continue
        key = (
            item["commodity"], item["geography"], item["base_unit"], item["source"],
            item["previous_date"], item["latest_date"],
        )
        peer = wholesale_by_key.get(key)
        if peer:
            item["wholesale_comparison"] = {
                "previous_price": peer["previous_price"],
                "latest_price": peer["latest_price"],
                "change_pct": peer["change_pct"],
                "previous_date": peer["previous_date"],
                "latest_date": peer["latest_date"],
            }

    retail = [item for item in current_items if item["price_type"] == "retail"]
    wholesale = [item for item in current_items if item["price_type"] == "wholesale"]
    comparable = [item for item in retail if item["change_pct"] is not None]

    # The AI sees all current retail items in one compact request; the generated
    # explanations are cached at the API process level by the endpoint.
    ai_result = explain_weekly_moves(retail)
    for item in retail:
        item["explanation"] = ai_result["explanations"].get(
            item["commodity"],
            "There is not enough matching evidence to explain this week's movement.",
        )

    up = [item for item in comparable if float(item["change_pct"]) > 0.05]
    down = [item for item in comparable if float(item["change_pct"]) < -0.05]
    unchanged = [
        item for item in comparable if abs(float(item["change_pct"])) <= 0.05
    ]
    top_increases = sorted(up, key=lambda item: float(item["change_pct"]), reverse=True)[:5]
    top_decreases = sorted(down, key=lambda item: float(item["change_pct"]))[:5]

    source_latest: dict[str, str] = {}
    for source, group in frame.groupby("source"):
        source_latest[str(source)] = group["observed_date"].max().date().isoformat()
    stale_sources = [
        {
            "source": source,
            "latest_observed_date": latest_date,
            "age_days": (as_of.date() - date.fromisoformat(latest_date)).days,
        }
        for source, latest_date in source_latest.items()
        if (as_of.date() - date.fromisoformat(latest_date)).days > 30
    ]

    comparison_dates = [
        (item["previous_date"], item["latest_date"])
        for item in comparable
        if item["previous_date"] and item["latest_date"]
    ]
    period_start = min((pair[0] for pair in comparison_dates), default=None)
    period_end = max((pair[1] for pair in comparison_dates), default=as_of.date().isoformat())

    # Sort the full price board by the magnitude of the seven-day movement.
    retail.sort(
        key=lambda item: abs(float(item["change_pct"]))
        if item["change_pct"] is not None else -1,
        reverse=True,
    )
    wholesale.sort(
        key=lambda item: abs(float(item["change_pct"]))
        if item["change_pct"] is not None else -1,
        reverse=True,
    )

    return {
        "status": "ok",
        "window_days": window_days,
        "period_start": period_start,
        "period_end": period_end,
        "as_of_date": as_of.date().isoformat(),
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "geography_note": "National prices are national averages, not the price at every local shop.",
        "summary": {
            "items_tracked": len(retail),
            "items_compared": len(comparable),
            "increased": len(up),
            "decreased": len(down),
            "little_changed": len(unchanged),
            "no_comparison": len(retail) - len(comparable),
        },
        "story": ai_result["overview"],
        "ai_mode": ai_result["mode"],
        "ai_available": ai_result["mode"] == "gemini",
        "ai_fallback_reason": ai_result.get("fallback_reason"),
        "retail_prices": retail,
        "wholesale_prices": wholesale,
        "top_increases": top_increases,
        "top_decreases": top_decreases,
        "stale_sources": stale_sources,
        "data_note": (
            "A seven-day change compares the latest report with the nearest earlier "
            "report around seven days before it. Missing reports are not treated as zero change."
        ),
    }
