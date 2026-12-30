from __future__ import annotations

import json
import logging
import math
import re
from collections.abc import Iterator
from pathlib import Path
from datetime import datetime
from typing import Any

import pandas as pd
import requests

from pricepath.sources.units import normalize_price

logger = logging.getLogger(__name__)

# Resource IDs are the public India Data Portal resource identifiers surfaced on
# the portal's resource pages. They are historical extracts of DoCA PMD data.
RESOURCE_IDS = {
    "retail": "45f8c494-03d2-46b5-aa1a-a5e3656c3da6",
    "wholesale_state": "e6b8a69f-2701-4017-b24a-d16614c62000",
}
DEFAULT_BASE_URL = "https://ckandev.indiadataportal.com"

# The historical CSVs expose a numeric price but omit its measurement unit.
# The reviewed mapping is maintained in data/commodity_unit_map.json so that
# analysts can inspect, version and update assumptions without editing code.
_UNIT_MAP_PATH = Path(__file__).resolve().parents[2] / "data" / "commodity_unit_map.json"
try:
    _UNIT_MAP_PAYLOAD = json.loads(_UNIT_MAP_PATH.read_text(encoding="utf-8"))
    DOCA_UNIT_MAP: dict[str, str] = {
        str(key).casefold(): str(value)
        for key, value in _UNIT_MAP_PAYLOAD.get("units", {}).items()
    }
    UNIT_MAPPING_VERSION = str(_UNIT_MAP_PAYLOAD.get("mapping_version", "unversioned"))
except (OSError, json.JSONDecodeError):
    DOCA_UNIT_MAP = {}
    UNIT_MAPPING_VERSION = "unavailable"


def _norm_key(value: Any) -> str:
    return re.sub(r"[^a-z0-9]+", "_", str(value).casefold()).strip("_")


def _get(row: dict[str, Any], *candidates: str) -> Any:
    lookup = {_norm_key(key): value for key, value in row.items()}
    for candidate in candidates:
        value = lookup.get(_norm_key(candidate))
        if value not in (None, ""):
            return value
    return None


def _parse_date(value: Any) -> str | None:
    """Parse source dates without reversing ISO year-month-day strings.

    India Data Portal resources expose a mix of ISO dates and day-first dates.
    Pandas' dayfirst=True can reinterpret an ISO value such as 2015-01-02 as
    2015-02-01, so ISO-looking values are parsed explicitly first.
    """
    if value is None or str(value).strip() == "":
        return None
    text = str(value).strip()
    try:
        if re.match(r"^\d{4}-\d{2}-\d{2}(?:$|[T ])", text):
            parsed = pd.to_datetime(text, dayfirst=False, errors="raise")
        elif re.match(r"^\d{4}/\d{1,2}/\d{1,2}(?:$|[T ])", text):
            parsed = pd.to_datetime(text, yearfirst=True, dayfirst=False, errors="raise")
        else:
            parsed = pd.to_datetime(text, dayfirst=True, errors="raise")
        return parsed.date().isoformat()
    except (ValueError, TypeError, OverflowError):
        return None


def _parse_price(value: Any) -> float | None:
    try:
        parsed = float(str(value).replace(",", "").strip())
    except (TypeError, ValueError):
        return None
    return parsed if math.isfinite(parsed) and parsed > 0 else None


def _normalise_commodity(value: str) -> str:
    text = re.sub(r"\s+", " ", value.strip())
    aliases = {
        "tur": "Tur/Arhar Dal", "arhar dal": "Tur/Arhar Dal", "tur dal": "Tur/Arhar Dal",
        "tur (arhar) dal": "Tur/Arhar Dal", "tur arhar dal": "Tur/Arhar Dal",
        "atta": "Atta (Wheat)", "wheat flour": "Atta (Wheat)", "masur dal": "Masoor Dal",
        "cummin seed": "Cummin Seed (whole)", "cumin seed": "Cummin Seed (whole)",
        "black pepper": "Black Pepper (whole)", "red chillies": "Red Chillies (whole)",
        "turmeric": "Turmeric (powder)", "bajra": "Bajra (whole)", "jowar": "Jowar (whole)",
        "ragi": "Ragi (whole)", "suji": "Suji (whole)", "maida": "Maida (wheat)",
        "tea": "Tea Loose", "salt": "Salt Pack (Iodised)",
        "groundnut oil": "Groundnut Oil (Packed)", "mustard oil": "Mustard Oil (Packed)",
        "vanaspati": "Vanaspati (Packed)", "soya oil": "Soya Oil (Packed)",
        "sunflower oil": "Sunflower Oil (Packed)", "palm oil": "Palm Oil (Packed)",
    }
    return aliases.get(text.casefold(), text)


class IndiaDataPortalSource:
    """Read historical DoCA retail/wholesale CSV resources from the CKAN-style IDP API.

    The source data is historical, not a live feed. It is intended for backtesting
    and long-run econometric estimation. Latest observations should continue to
    arrive from the official DoCA/CEDA adapters.
    """

    def __init__(self, base_url: str = DEFAULT_BASE_URL, timeout: int = 90, page_size: int = 10000):
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout
        self.page_size = max(100, min(page_size, 50000))
        self.stats: dict[str, int] = {}
        self.session = requests.Session()
        self.session.headers.update({
            "User-Agent": "PRICEPATH-India/0.3 historical-research-client",
            "Accept": "application/json, text/csv, */*",
        })

    def _action(self, action: str, params: dict[str, Any]) -> dict[str, Any]:
        response = self.session.get(f"{self.base_url}/api/3/action/{action}", params=params, timeout=self.timeout)
        response.raise_for_status()
        payload = response.json()
        if not payload.get("success"):
            raise RuntimeError(f"India Data Portal CKAN action '{action}' returned success=false: {payload}")
        return payload["result"]

    def _resource(self, resource_id: str) -> dict[str, Any]:
        return self._action("resource_show", {"id": resource_id})

    def _iter_resource_rows(self, resource_id: str, filters: dict[str, str] | None = None) -> Iterator[dict[str, Any]]:
        self.price_field_unit = None
        resource = self._resource(resource_id)
        if resource.get("datastore_active"):
            offset = 0
            total = None
            while total is None or offset < total:
                params = {"resource_id": resource_id, "limit": self.page_size, "offset": offset, "sort": "_id asc"}
                if filters:
                    params["filters"] = json.dumps(filters)
                result = self._action("datastore_search", params)
                units = [field.get("info", {}).get("units") for field in result.get("fields", [])
                         if field.get("id", "").casefold() == "price"]
                if units:
                    self.price_field_unit = units[0]
                batch = result.get("records", [])
                reported_total = result.get("total")
                if reported_total is not None:
                    total = int(reported_total)
                if not batch:
                    break
                for row in batch:
                    yield row
                offset += len(batch)
                if total is None and len(batch) < self.page_size:
                    break
            return

        download_url = resource.get("url")
        if not download_url:
            raise RuntimeError(f"IDP resource {resource_id} has no datastore and no download URL")
        with self.session.get(download_url, stream=True, timeout=self.timeout) as response:
            response.raise_for_status()
            response.raw.decode_content = True
            for chunk in pd.read_csv(response.raw, chunksize=50000):
                for row in chunk.to_dict(orient="records"):
                    yield row

    @staticmethod
    def normalize_row(row: dict[str, Any], price_type: str, resource_id: str, field_unit: str | None = None) -> dict[str, Any] | None:
        observed_date = _parse_date(_get(row, "Date", "date", "observation_date"))
        state = _get(row, "State Name", "state_name", "state")
        commodity_value = _get(row, "Commodity", "commodity", "item")
        raw_price = _parse_price(_get(row, "Price", "price", "value"))
        if not observed_date or not state or not commodity_value or raw_price is None:
            return None

        commodity = _normalise_commodity(str(commodity_value))
        normalized_price_type = "wholesale" if price_type == "wholesale_state" else "retail"
        # Field-level metadata reports retail Rs/Kg and wholesale Rs/Qtl.
        # Apply only to commodities with a compatible mass-based DoCA definition.
        # Unknown/non-kg items and missing/conflicting metadata fail closed.
        expected = "rs/kg" if normalized_price_type == "retail" else "rs/qtl"
        reported = str(field_unit or "").casefold().replace(".", "").replace(" ", "")
        source_unit = None
        if DOCA_UNIT_MAP.get(commodity.casefold()) == "1 kg" and reported == expected:
            source_unit = "1 kg" if normalized_price_type == "retail" else "100 kg"
        quality_status = "valid" if source_unit else "unit_unverified"
        if source_unit:
            normalized_price, base_unit, conversion_note = normalize_price(raw_price, source_unit)
            unit_mapping_status = "provisional_source_field_metadata"
            conversion_note += " Source price field metadata supports this conversion; commodity/year convention remains provisional."
        else:
            normalized_price, base_unit = raw_price, "unit_unverified"
            unit_mapping_status = "unmapped"
            conversion_note = "No compatible price field unit and commodity unit definition; excluded from matched analysis."

        state_name = re.sub(r"\s+", " ", str(state).strip())
        state_name = "Telangana" if state_name.casefold() in {"telangana", "telengana"} else state_name
        row_date = observed_date
        state_code = _get(row, "State Code", "state_code")
        record_id = f"idp:{price_type}:{state_code or state_name}:{commodity.casefold()}:{row_date}"
        return {
            "source": "IDP_DOCA_HISTORICAL",
            "source_record_id": record_id,
            "observed_date": row_date,
            "commodity": commodity,
            "geography": state_name,
            "price_type": normalized_price_type,
            "price_value": normalized_price,
            "base_unit": base_unit,
            "source_unit": source_unit or "unverified in source resource",
            "market_level": "state_average",
            "is_simulated": False,
            "quality_status": quality_status,
            "quality_notes": conversion_note,
            "metadata": {
                "resource_id": resource_id,
                "source_url": f"{DEFAULT_BASE_URL}/dataset/price-monitoring/resource/{resource_id}",
                "license": "Open Data Commons Attribution License (as displayed by India Data Portal)",
                "resource_time_coverage": "Retail 2015-2023; State wholesale 2015-2024 (portal metadata; verify actual rows)",
                "source_row_state_code": state_code,
                "raw_commodity": str(commodity_value),
                "raw_price": raw_price,
                "unit_mapping_reference": "IDP datastore price field units + DoCA commodity unit concordance",
                "published_field_unit": field_unit,
                "unit_mapping_version": UNIT_MAPPING_VERSION,
                "unit_mapping_verified": False,
                "unit_mapping_status": unit_mapping_status,
            },
        }

    def iter_batches(
        self,
        price_type: str,
        batch_size: int = 5000,
        state_filter: str | None = None,
        start_date: str | None = None,
        end_date: str | None = None,
        commodity_filter: str | None = None,
    ) -> Iterator[list[dict[str, Any]]]:
        if price_type not in RESOURCE_IDS:
            raise ValueError(f"Unsupported IDP price type: {price_type}")
        resource_id = RESOURCE_IDS[price_type]
        if start_date:
            datetime.strptime(start_date, "%Y-%m-%d")
        if end_date:
            datetime.strptime(end_date, "%Y-%m-%d")
        state_key = state_filter.casefold().strip() if state_filter else None
        self.stats = {"raw_rows_scanned": 0, "invalid_rows_rejected": 0,
                      "rows_filtered_by_state": 0, "rows_filtered_by_date": 0,
                      "unit_unverified_rows": 0, "provisional_unit_mappings": 0}
        batch: list[dict[str, Any]] = []
        filters = {}
        if state_key == "telangana":
            filters["state_code"] = "36"
        if commodity_filter:
            filters["commodity"] = commodity_filter
        for row in self._iter_resource_rows(resource_id, filters):
            self.stats["raw_rows_scanned"] += 1
            record = self.normalize_row(row, price_type, resource_id, self.price_field_unit)
            if record is None:
                self.stats["invalid_rows_rejected"] += 1
                continue
            if commodity_filter and record["commodity"].casefold() != commodity_filter.casefold():
                continue
            if state_key and record["geography"].casefold() != state_key:
                self.stats["rows_filtered_by_state"] += 1
                continue
            if ((start_date and record["observed_date"] < start_date)
                    or (end_date and record["observed_date"] > end_date)):
                self.stats["rows_filtered_by_date"] += 1
                continue
            if record["quality_status"] == "unit_unverified":
                self.stats["unit_unverified_rows"] += 1
            elif record.get("metadata", {}).get("unit_mapping_status") == "provisional_source_field_metadata":
                self.stats["provisional_unit_mappings"] += 1
            batch.append(record)
            if len(batch) >= batch_size:
                yield batch
                batch = []
        if batch:
            yield batch
