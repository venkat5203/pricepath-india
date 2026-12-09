from __future__ import annotations

import logging
import re
import time
from datetime import date, datetime
from io import StringIO
from typing import Any

import pandas as pd
import requests

from pricepath.config import settings
from pricepath.sources.units import normalize_price

logger = logging.getLogger(__name__)
DATE_RE = re.compile(r"\b(\d{2}/\d{2}/\d{4})\b")
NUMBER_RE = re.compile(r"^\s*([0-9][0-9,]*(?:\.\d+)?)")


def _dates_from_html(html: str, report_date: date) -> list[date]:
    """Read the six explicit report dates; never invent dates for missing anchors."""
    found: list[date] = []
    for token in DATE_RE.findall(html):
        try:
            parsed = datetime.strptime(token, "%d/%m/%Y").date()
            if parsed not in found:
                found.append(parsed)
        except ValueError:
            continue
    if not found or found[0] != report_date:
        found = [report_date] + [item for item in found if item != report_date]
    if len(found) < 6:
        raise ValueError(
            f"DoCA report exposes {len(found)} explicit date anchors; expected 6. "
            "No synthetic comparison dates will be substituted."
        )
    return found[:6]


def _parse_price(cell: Any) -> float | None:
    match = NUMBER_RE.search(str(cell).replace("\xa0", " ").replace("₹", ""))
    if not match:
        return None
    try:
        return float(match.group(1).replace(",", ""))
    except ValueError:
        return None


def parse_doca_html(html: str, price_type: str, source_url: str) -> list[dict[str, Any]]:
    """Parse DoCA's daily summary page into dated price observations.

    DoCA pages show today's price and comparison columns (1 week, 1 month, 6 months,
    1 year and 2 years). Each reported historical value is saved with its own date.
    """
    text = re.sub(r"\s+", " ", html)
    match = re.search(r"Date:\s*(\d{2}/\d{2}/\d{4})", text, flags=re.IGNORECASE)
    if not match:
        raise ValueError("DoCA report date was not found in the page; refusing to assign the local date")
    report_date = datetime.strptime(match.group(1), "%d/%m/%Y").date()
    date_points = _dates_from_html(html, report_date)

    tables = pd.read_html(StringIO(html), header=None)
    output: list[dict[str, Any]] = []
    seen: set[tuple[str, str]] = set()
    for table in tables:
        if table.shape[1] < 4:
            continue
        frame = table.fillna("").astype(str)
        for _, row in frame.iterrows():
            values = [str(value).strip() for value in row.tolist()]
            if len(values) < 4:
                continue
            commodity = values[0]
            source_unit = values[1]
            lower = commodity.lower()
            if not commodity or lower in {"commodities", "commodity", "date:", "price as on"}:
                continue
            if any(term in lower for term in ("all india average", "daily average", "source:")):
                continue
            # Data rows have a known unit in column 2 and numeric values thereafter.
            if not re.search(r"kg|gm|ltr|litre|dozen", source_unit, flags=re.IGNORECASE):
                continue
            price_cells = values[2:8]
            if len(price_cells) < 2:
                continue
            for index, cell in enumerate(price_cells[:6]):
                price = _parse_price(cell)
                if price is None or index >= len(date_points):
                    continue
                normalized, base_unit, conversion_note = normalize_price(price, source_unit)
                observed = date_points[index]
                dedupe_key = (commodity.casefold(), observed.isoformat())
                if dedupe_key in seen:
                    continue
                seen.add(dedupe_key)
                output.append({
                    "source": "DOCA_PRICE_MONITORING",
                    "source_record_id": f"doca:{price_type}:{commodity}:{observed.isoformat()}",
                    "observed_date": observed.isoformat(),
                    "commodity": commodity,
                    "geography": "India",
                    "price_type": price_type,
                    "price_value": normalized,
                    "base_unit": base_unit,
                    "source_unit": source_unit,
                    "market_level": "national_average",
                    "is_simulated": False,
                    "quality_status": "valid",
                    "quality_notes": conversion_note,
                    "metadata": {
                        "source_url": source_url,
                        "published_price": price,
                        "published_unit": source_unit,
                        "comparison_anchor_index": index,
                        "report_date": report_date.isoformat(),
                        "granularity": "all_india_average_snapshot",
                    },
                })
    if not output:
        raise ValueError("Could not identify commodity price rows in the DoCA report HTML")
    return output


def fetch_doca_report(
    url: str,
    price_type: str,
    timeout: int = 30,
    max_attempts: int = 2,
) -> list[dict[str, Any]]:
    """Fetch a DoCA snapshot with one bounded retry for transient network/server faults."""
    headers = {"User-Agent": "PRICEPATH-India/0.1 (public-data research project)"}
    attempts = max(1, min(max_attempts, 3))
    for attempt in range(1, attempts + 1):
        try:
            response = requests.get(url, headers=headers, timeout=timeout)
            if response.status_code in {429, 500, 502, 503, 504} and attempt < attempts:
                logger.warning(
                    "DoCA %s endpoint returned HTTP %s; retrying once",
                    price_type,
                    response.status_code,
                )
                time.sleep(2 * attempt)
                continue
            response.raise_for_status()
            return parse_doca_html(response.text, price_type=price_type, source_url=url)
        except (requests.exceptions.Timeout, requests.exceptions.ConnectionError):
            if attempt >= attempts:
                raise
            logger.warning(
                "DoCA %s endpoint timed out or disconnected; retrying once",
                price_type,
            )
            time.sleep(2 * attempt)
    raise RuntimeError(f"DoCA {price_type} request failed after {attempts} attempts.")


def fetch_both_doca_reports() -> list[dict[str, Any]]:
    records: list[dict[str, Any]] = []
    records.extend(fetch_doca_report(settings.doca_retail_url, "retail"))
    records.extend(fetch_doca_report(settings.doca_wholesale_url, "wholesale"))
    return records
