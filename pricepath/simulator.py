from __future__ import annotations

import math
from datetime import date, datetime, timedelta, timezone
from uuid import uuid4

import numpy as np

from pricepath.db import insert_observations


COMMODITIES = {
    "Rice": {"retail": 43.0, "markup": 1.10, "shock": 0.22},
    "Onion": {"retail": 34.0, "markup": 1.28, "shock": 0.42},
    "Tomato": {"retail": 31.0, "markup": 1.35, "shock": 0.60},
    "Potato": {"retail": 27.0, "markup": 1.25, "shock": 0.28},
    "Tur Dal": {"retail": 142.0, "markup": 1.12, "shock": 0.18},
    "Sunflower Oil": {"retail": 185.0, "markup": 1.08, "shock": 0.16},
}


def build_demo_records(days: int = 730, end_date: date | None = None) -> list[dict]:
    """Generate explicitly synthetic daily prices with a fast upstream recovery and slow retail recovery."""
    rng = np.random.default_rng(20261208)
    end = end_date or date.today()
    start = end - timedelta(days=days - 1)
    records: list[dict] = []

    for commodity, config in COMMODITIES.items():
        retail_base = float(config["retail"])
        wholesale_base = retail_base / float(config["markup"])
        shock_start = end - timedelta(days=170)
        wholesale_ramp_days = 12
        wholesale_hold_days = 20
        wholesale_fall_days = 10
        retail_delay_days = 2
        retail_peak = float(config["shock"]) * 0.82

        for day_offset in range(days):
            observed = start + timedelta(days=day_offset)
            elapsed = (observed - shock_start).days
            upstream_shock = 0.0
            if 0 <= elapsed < wholesale_ramp_days:
                upstream_shock = float(config["shock"]) * elapsed / wholesale_ramp_days
            elif wholesale_ramp_days <= elapsed < wholesale_ramp_days + wholesale_hold_days:
                upstream_shock = float(config["shock"])
            elif wholesale_ramp_days + wholesale_hold_days <= elapsed < wholesale_ramp_days + wholesale_hold_days + wholesale_fall_days:
                fall_elapsed = elapsed - wholesale_ramp_days - wholesale_hold_days
                upstream_shock = float(config["shock"]) * (1 - fall_elapsed / wholesale_fall_days)

            retail_elapsed = elapsed - retail_delay_days
            retail_shock = 0.0
            if 0 <= retail_elapsed < wholesale_ramp_days:
                retail_shock = retail_peak * retail_elapsed / wholesale_ramp_days
            elif retail_elapsed >= wholesale_ramp_days:
                recovery_elapsed = max(0, retail_elapsed - wholesale_ramp_days - wholesale_hold_days - wholesale_fall_days)
                # After upstream cost returns near baseline, most of the retail increase persists.
                retail_shock = retail_peak * max(0.88, 1.0 - 0.12 * recovery_elapsed / 240.0)

            wholesale_noise = rng.normal(0, 0.00035)
            retail_noise = rng.normal(0, 0.00035)
            wholesale_price = wholesale_base * (1 + upstream_shock) * (1 + wholesale_noise)
            retail_price = retail_base * (1 + retail_shock) * (1 + retail_noise)

            for price_type, price in (("wholesale", wholesale_price), ("retail", retail_price)):
                records.append({
                    "source": "SIMULATOR",
                    "source_record_id": f"sim:{commodity}:{price_type}:{observed.isoformat()}",
                    "observed_date": observed.isoformat(),
                    "commodity": commodity,
                    "geography": "SIMULATED - Telangana sample market",
                    "price_type": price_type,
                    "price_value": round(float(price), 4),
                    "base_unit": "kg",
                    "source_unit": "SIMULATED INR/kg",
                    "market_level": "synthetic_market",
                    "is_simulated": True,
                    "quality_status": "synthetic",
                    "quality_notes": "Artificially generated data for testing; not an observed market price.",
                    "metadata": {"scenario": "upstream_cost_shock_fast_recovery_retail_price_stickiness", "seed": 20261208},
                })
    return records


def seed_demo_data(days: int = 730) -> tuple[int, int]:
    return insert_observations(build_demo_records(days=days))


def emit_demo_event(commodity: str = "Onion", shock_pct: float = 0.20) -> dict:
    """Emit one new, synthetic market shock event for the live event demonstration."""
    from datetime import datetime, timezone

    event_time = datetime.now(timezone.utc)
    now = event_time.date()
    event_id = uuid4().hex[:12]
    base = COMMODITIES.get(commodity, COMMODITIES["Onion"])
    from pricepath.db import fetch_all
    records = []
    for price_type, multiplier in (("wholesale", 1.0), ("retail", 0.72)):
        baseline_rows = fetch_all(
            """SELECT price_value FROM price_observations
               WHERE source='SIMULATOR' AND commodity=? AND price_type=?
                 AND geography='SIMULATED - Telangana sample market' AND observed_date<=?
               ORDER BY observed_date DESC, id DESC LIMIT 1""",
            (commodity, price_type, (now - timedelta(days=30)).isoformat()),
        )
        if baseline_rows:
            base_value = float(baseline_rows[0]["price_value"])
        else:
            base_value = float(base["retail"]) / float(base["markup"]) if price_type == "wholesale" else float(base["retail"])
        value = base_value * (1 + shock_pct * multiplier)
        records.append({
            "source": "SIMULATOR",
            "source_record_id": f"sim-event:{commodity}:{price_type}:{event_time.isoformat()}:{event_id}",
            "observed_date": now.isoformat(),
            "commodity": commodity,
            "geography": "SIMULATED - Telangana sample market",
            "price_type": price_type,
            "price_value": round(value, 4),
            "base_unit": "kg",
            "source_unit": "SIMULATED INR/kg",
            "market_level": "synthetic_market",
            "is_simulated": True,
            "quality_status": "synthetic",
            "quality_notes": "Manually triggered simulated event; not a real market price.",
            "metadata": {"event": "simulated_price_event", "shock_pct": shock_pct, "event_id": event_id,
                         "event_time": event_time.isoformat()},
        })
    insert_observations(records)
    return {"commodity": commodity, "date": now.isoformat(), "event_time": event_time.isoformat(),
            "shock_pct": shock_pct, "records": len(records), "source": "SIMULATED"}
