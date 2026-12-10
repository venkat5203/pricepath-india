from __future__ import annotations

import json
import os
import sys
import time
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import requests

RESOURCE_ID = "9ef84268-d588-465a-a308-a864a43d0070"
API_URL = f"https://api.data.gov.in/resource/{RESOURCE_ID}"
PUBLIC_API_KEY = "579b464db66ec23bdd000001cdc3b564546246a772a26393094f5645"
PAGE_SIZE = 500
MAX_RECORDS = 50_000
OUTPUT = Path(__file__).resolve().parents[1] / "web" / "data" / "market_prices_latest.json"


def fetch_page(session: requests.Session, api_key: str, offset: int) -> dict[str, Any]:
    params = {
        "api-key": api_key,
        "format": "json",
        "limit": PAGE_SIZE,
        "offset": offset,
    }
    last_error: Exception | None = None
    for attempt in range(5):
        try:
            response = session.get(
                API_URL,
                params=params,
                timeout=(10, 45),
                headers={
                    "Accept": "application/json",
                    "User-Agent": "RATEORA-India/1.0 (daily public market-price snapshot)",
                },
            )
            if response.status_code == 429 or response.status_code >= 500:
                response.raise_for_status()
            response.raise_for_status()
            payload = response.json()
            if not isinstance(payload, dict) or not isinstance(payload.get("records"), list):
                raise ValueError("Government dataset response has no records list.")
            return payload
        except (requests.RequestException, ValueError) as exc:
            last_error = exc
            if attempt == 4:
                break
            time.sleep(min(2 ** attempt, 12))
    raise RuntimeError(f"Could not fetch data.gov.in offset {offset}: {type(last_error).__name__}") from last_error


def main() -> int:
    api_key = os.environ.get("DATA_GOV_API_KEY", "").strip() or PUBLIC_API_KEY
    session = requests.Session()

    first = fetch_page(session, api_key, 0)
    total = int(first.get("total") or len(first["records"]))
    if total <= 0 or total > MAX_RECORDS:
        raise RuntimeError(f"Unexpected source record count: {total}")

    source_updated = str(first.get("updated_date") or first.get("updated_on") or "")
    records: list[dict[str, Any]] = list(first["records"])
    for offset in range(PAGE_SIZE, total, PAGE_SIZE):
        payload = fetch_page(session, api_key, offset)
        page_updated = str(payload.get("updated_date") or payload.get("updated_on") or "")
        if source_updated and page_updated and source_updated != page_updated:
            raise RuntimeError("The source changed during pagination; refusing to publish a mixed snapshot.")
        page_records = payload["records"]
        if not page_records:
            break
        records.extend(page_records)
        print(f"Fetched {min(len(records), total):,} / {total:,} records", flush=True)

    if len(records) < total:
        raise RuntimeError(f"Incomplete snapshot: fetched {len(records)} of {total} records.")

    required = ("state", "district", "market", "commodity", "arrival_date")
    valid: list[dict[str, Any]] = []
    skipped = 0
    seen: set[tuple[str, ...]] = set()
    for row in records:
        if not isinstance(row, dict) or any(not str(row.get(field, "")).strip() for field in required):
            skipped += 1
            continue
        try:
            minimum = float(str(row.get("min_price", "")).replace(",", ""))
            maximum = float(str(row.get("max_price", "")).replace(",", ""))
            modal = float(str(row.get("modal_price", "")).replace(",", ""))
        except (TypeError, ValueError):
            skipped += 1
            continue
        if minimum <= 0 or maximum <= 0 or modal <= 0 or minimum > modal or modal > maximum:
            skipped += 1
            continue

        clean = {
            "state": str(row["state"]).strip(),
            "district": str(row["district"]).strip(),
            "market": str(row["market"]).strip(),
            "commodity": str(row["commodity"]).strip(),
            "variety": str(row.get("variety") or "").strip(),
            "grade": str(row.get("grade") or "").strip(),
            "arrival_date": str(row["arrival_date"]).strip(),
            "min_price": round(minimum, 2),
            "max_price": round(maximum, 2),
            "modal_price": round(modal, 2),
        }
        key = tuple(
            clean[name].casefold()
            for name in ("state", "district", "market", "commodity", "variety", "grade", "arrival_date")
        )
        if key in seen:
            continue
        seen.add(key)
        valid.append(clean)

    if not valid:
        raise RuntimeError("No valid market records remained after validation.")

    states = sorted({row["state"] for row in valid})
    districts = sorted({(row["state"], row["district"]) for row in valid})
    markets = sorted({(row["state"], row["district"], row["market"]) for row in valid})
    commodities = sorted({row["commodity"] for row in valid})
    def report_date_key(value: str) -> tuple[int, int, int]:
        day, month, year = (int(part) for part in value.split("/"))
        return year, month, day

    newest_report = max((row["arrival_date"] for row in valid), key=report_date_key)

    snapshot = {
        "schema_version": 1,
        "source": {
            "name": "AGMARKNET via Government Open Data Platform India",
            "publisher": "Directorate of Marketing & Inspection, Ministry of Agriculture & Farmers Welfare",
            "resource_id": RESOURCE_ID,
            "resource_url": "https://data.gov.in/resource/current-daily-price-various-commodities-various-markets-mandi",
            "api_url": API_URL,
            "unit": "₹ per quintal",
            "update_frequency": "Daily, as participating markets report",
            "data_level": "Market-reported modal, minimum and maximum prices; not a guaranteed retail shop price",
        },
        "snapshot": {
            "fetched_at_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "source_updated_at": source_updated or None,
            "source_record_count": total,
            "valid_record_count": len(valid),
            "skipped_record_count": skipped,
            "state_count": len(states),
            "district_count": len(districts),
            "market_count": len(markets),
            "commodity_count": len(commodities),
            "latest_arrival_date": newest_report,
            "states": states,
        },
        "records": valid,
    }

    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    temporary = OUTPUT.with_suffix(".json.tmp")
    temporary.write_text(
        json.dumps(snapshot, ensure_ascii=False, separators=(",", ":")) + "\n",
        encoding="utf-8",
    )
    temporary.replace(OUTPUT)

    state_counts = Counter(row["state"] for row in valid)
    print(
        json.dumps(
            {
                "output": str(OUTPUT),
                "snapshot": snapshot["snapshot"],
                "top_state_record_counts": state_counts.most_common(12),
                "file_bytes": OUTPUT.stat().st_size,
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        print(f"Market snapshot refresh failed: {type(exc).__name__}: {exc}", file=sys.stderr)
        raise
