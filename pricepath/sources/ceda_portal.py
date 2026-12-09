from __future__ import annotations

import json
import logging
import time
from datetime import date, timedelta
from typing import Any

import requests

from pricepath.config import settings

logger = logging.getLogger(__name__)


class CedaPortalSource:
    """Bearer-authenticated client for the current CEDA Agri Market Data API.

    This adapter requests district-level observations. It deliberately keeps the
    API's published price unit and arrival quantity unit separate. It does not
    convert a value to INR/kg or infer an arrival unit.
    """

    _catalogue_cache: dict[
        tuple[str, str, tuple[str, ...]],
        tuple[float, dict[str, int], dict[str, tuple[int, dict[int, str]]]],
    ] = {}
    _catalogue_cache_ttl_seconds = 6 * 60 * 60

    def __init__(self, api_key: str | None = None, base_url: str | None = None,
                 timeout: int = 45):
        self.api_key = (api_key if api_key is not None else settings.ceda_api_key).strip()
        self.base_url = (base_url or settings.ceda_api_base_url).rstrip("/")
        self.timeout = timeout
        if not self.api_key:
            raise ValueError("CEDA_API_KEY is required for the current CEDA Data Portal API.")
        self.session = requests.Session()
        self.session.headers.update({
            "Authorization": f"Bearer {self.api_key}",
            "Accept": "application/json",
            "Content-Type": "application/json",
            "User-Agent": "PRICEPATH-India/0.5 research client",
        })

    def _get(self, endpoint: str, params: dict[str, Any] | None = None) -> Any:
        response = self.session.get(
            f"{self.base_url}/{endpoint.lstrip('/')}",
            params=params,
            timeout=self.timeout,
        )
        if response.status_code == 401:
            raise PermissionError("CEDA API rejected the bearer key (401). Check the Render CEDA_API_KEY secret.")
        response.raise_for_status()
        return response.json()

    def _post(self, endpoint: str, payload: dict[str, Any]) -> Any:
        response = self.session.post(
            f"{self.base_url}/{endpoint.lstrip('/')}",
            json=payload,
            timeout=self.timeout,
        )
        if response.status_code == 401:
            raise PermissionError("CEDA API rejected the bearer key (401). Check the Render CEDA_API_KEY secret.")
        if response.status_code == 429:
            raise RuntimeError("CEDA API rate limit reached (429). Retry after the provider's rate-limit window.")
        response.raise_for_status()
        return response.json()

    @staticmethod
    def _data(payload: Any, key: str) -> list[dict[str, Any]]:
        """Unwrap the provider's documented list and its API gateway output envelope."""
        current = payload
        for _ in range(5):
            if isinstance(current, str):
                try:
                    current = json.loads(current)
                except (TypeError, ValueError):
                    return []
            if isinstance(current, list):
                return [row for row in current if isinstance(row, dict)]
            if not isinstance(current, dict):
                return []
            if key in current:
                current = current[key]
                continue
            if "data" in current:
                current = current["data"]
                continue
            if "output" in current:
                current = current["output"]
                continue
            if "results" in current:
                current = current["results"]
                continue
            if "items" in current:
                current = current["items"]
                continue
            if "rows" in current:
                current = current["rows"]
                continue
            if ("id" in current and "name" in current) or (
                "state_id" in current and "state_name" in current
            ):
                return [current]
            return []
        return []

    def _catalogues(
        self, state_name: str
    ) -> tuple[dict[str, int], dict[str, tuple[int, dict[int, str]]]]:
        cache_key = (
            self.base_url,
            state_name.casefold(),
            tuple(str(item) for item in settings.ceda_commodities),
        )
        cached = self._catalogue_cache.get(cache_key)
        if cached and cached[0] > time.monotonic():
            commodity_ids, cached_geographies = cached[1], cached[2]
            return commodity_ids.copy(), {
                name: (state_id, districts.copy())
                for name, (state_id, districts) in cached_geographies.items()
            }

        commodity_payload = self._get("agmarknet/commodities")
        commodity_rows = self._data(commodity_payload, "commodities")
        if not commodity_rows:
            payload_keys = (
                sorted(str(key) for key in commodity_payload.keys())
                if isinstance(commodity_payload, dict)
                else [type(commodity_payload).__name__]
            )
            raise ValueError(
                "CEDA v1 commodity endpoint returned no catalogue rows "
                f"(response fields: {payload_keys})."
            )

        catalogue: dict[str, int] = {}
        for row in commodity_rows:
            # The live v1 response uses commodity_id/commodity_name, while
            # the interactive documentation example shows id/name.
            name = str(row.get("commodity_name") or row.get("name") or "").strip()
            identifier = row.get("commodity_id", row.get("id"))
            if name and identifier is not None:
                catalogue[name.casefold()] = int(identifier)

        wanted: dict[str, int] = {}
        for target in settings.ceda_commodities:
            exact = catalogue.get(target.casefold())
            if exact is not None:
                wanted[target] = exact
                continue
            partial = [
                (name, identifier)
                for name, identifier in catalogue.items()
                if target.casefold() in name
            ]
            if len(partial) == 1:
                wanted[target] = partial[0][1]
            elif len(partial) > 1:
                logger.warning(
                    "CEDA v1 commodity match for %s is ambiguous; skipping it",
                    target,
                )

        if not wanted:
            available_names = sorted(catalogue.keys())[:30]
            raise ValueError(
                "CEDA v1 commodity catalogue has "
                f"{len(catalogue)} named entries but none match the configured commodities "
                f"{list(settings.ceda_commodities)}. "
                f"Available names (first 30): {available_names}. "
                f"First row fields: {sorted(commodity_rows[0].keys()) if commodity_rows else []}"
            )

        # The CEDA Swagger contract describes geographies as a shared
        # states-and-districts catalogue; it is not commodity-scoped.
        geography_payload = self._get("agmarknet/geographies")
        geography_rows = self._data(geography_payload, "geographies")
        state_rows = [
            row for row in geography_rows
            if str(
                row.get("census_state_name")
                or row.get("state_name")
                or row.get("state")
                or ""
            ).casefold() == state_name.casefold()
        ]
        districts: dict[int, str] = {}
        state_id: int | None = None
        for row in state_rows:
            raw_state_id = row.get("census_state_id", row.get("state_id"))
            raw_district_id = row.get("census_district_id", row.get("district_id"))
            district_name = row.get("census_district_name", row.get("district_name"))
            if raw_state_id is not None and state_id is None:
                state_id = int(raw_state_id)
            if raw_district_id is not None and district_name:
                districts[int(raw_district_id)] = str(district_name)

        if state_id is None or not districts:
            preview = geography_rows[:5]
            diagnostics = {
                "response_fields": (
                    sorted(str(key) for key in geography_payload.keys())
                    if isinstance(geography_payload, dict)
                    else [type(geography_payload).__name__]
                ),
                "row_fields": sorted(str(key) for key in preview[0].keys()) if preview else [],
                "state_labels": [
                    str(
                        row.get("census_state_name")
                        or row.get("state_name")
                        or row.get("state")
                        or row.get("name")
                        or ""
                    )
                    for row in preview
                ],
                "sample": preview[:1],
            }
            raise ValueError(
                f"CEDA v1 geography catalogue did not contain usable {state_name} "
                f"district rows. Diagnostics: {diagnostics}"
            )

        geographies = {
            commodity: (state_id, districts.copy())
            for commodity in wanted
        }
        self._catalogue_cache[cache_key] = (
            time.monotonic() + self._catalogue_cache_ttl_seconds,
            wanted.copy(),
            {
                name: (area_id, area_districts.copy())
                for name, (area_id, area_districts) in geographies.items()
            },
        )
        return wanted, geographies

    def _date_range(self, start_date: date | None, end_date: date | None) -> tuple[str, str]:
        end = end_date or date.today()
        start = start_date or (end - timedelta(days=settings.ceda_lookback_days))
        return start.isoformat(), end.isoformat()

    @staticmethod
    def _district(row: dict[str, Any], districts: dict[int, str]) -> tuple[int | None, str]:
        raw = row.get("census_district_id")
        try:
            identifier = int(raw) if raw is not None else None
        except (TypeError, ValueError):
            identifier = None
        return identifier, districts.get(identifier, f"District ID {identifier}" if identifier else "Telangana")

    def fetch_prices(self, state_name: str = "Telangana",
                     start_date: date | None = None,
                     end_date: date | None = None) -> list[dict[str, Any]]:
        commodity_ids, geographies = self._catalogues(state_name)
        from_date, to_date = self._date_range(start_date, end_date)
        records: list[dict[str, Any]] = []
        for commodity, commodity_id in commodity_ids.items():
            geography = geographies.get(commodity)
            if geography is None:
                continue
            state_id, districts = geography
            payload = {
                "commodity_id": commodity_id,
                "state_id": state_id,
                "district_id": sorted(districts),
                "from_date": from_date,
                "to_date": to_date,
            }
            response = self._post("agmarknet/prices", payload)
            for row in self._data(response, "data"):
                observed = str(row.get("date") or "")[:10]
                modal = self._positive(row.get("modal_price"))
                if not observed or modal is None:
                    continue
                district_id, district_name = self._district(row, districts)
                records.append({
                    "source": "CEDA_AGMARKNET_V1",
                    "source_record_id": (
                        f"ceda-v1:price:{state_id}:{district_id}:{commodity_id}:{observed}"
                    ),
                    "observed_date": observed,
                    "commodity": commodity,
                    "geography": f"{state_name}, {district_name}",
                    "price_type": "mandi_modal",
                    "price_value": modal,
                    "base_unit": "source_price_unit",
                    "source_unit": "CEDA API modal price (published unit; unconverted)",
                    "market_level": "district_aggregate" if district_id else "state_aggregate",
                    "is_simulated": False,
                    "quality_status": "valid",
                    "quality_notes": "Current CEDA Data Portal API district-level observation; source unit retained without conversion.",
                    "metadata": {
                        "source_url": f"{self.base_url}/agmarknet/prices",
                        "provider": "CEDA Data Portal API",
                        "state_id": state_id,
                        "district_id": district_id,
                        "district_name": district_name,
                        "commodity_id": commodity_id,
                        "market_id": row.get("market_id"),
                        "modal_price_source_value": modal,
                        "minimum_price_source_value": self._positive(row.get("min_price")),
                        "maximum_price_source_value": self._positive(row.get("max_price")),
                        "price_unit_verified": False,
                        "raw_response_fields": list(row.keys()),
                    },
                })
        return records

    def fetch_quantities(self, state_name: str = "Telangana",
                         start_date: date | None = None,
                         end_date: date | None = None) -> list[dict[str, Any]]:
        commodity_ids, geographies = self._catalogues(state_name)
        from_date, to_date = self._date_range(start_date, end_date)
        records: list[dict[str, Any]] = []
        for commodity, commodity_id in commodity_ids.items():
            geography = geographies.get(commodity)
            if geography is None:
                continue
            state_id, districts = geography
            payload = {
                "commodity_id": commodity_id,
                "state_id": state_id,
                "district_id": sorted(districts),
                "from_date": from_date,
                "to_date": to_date,
            }
            response = self._post("agmarknet/quantities", payload)
            for row in self._data(response, "data"):
                observed = str(row.get("date") or "")[:10]
                quantity = self._positive(row.get("quantity"))
                if not observed or quantity is None:
                    continue
                district_id, district_name = self._district(row, districts)
                records.append({
                    "source": "CEDA_AGMARKNET_V1",
                    "source_record_id": (
                        f"ceda-v1:quantity:{state_id}:{district_id}:{commodity_id}:{observed}"
                    ),
                    "observed_date": observed,
                    "commodity": commodity,
                    "geography": f"{state_name}, {district_name}",
                    "quantity_value": quantity,
                    "source_unit": "CEDA API quantity (published unit; not exposed in response)",
                    "market_level": "district_aggregate" if district_id else "state_aggregate",
                    "is_simulated": False,
                    "metadata": {
                        "source_url": f"{self.base_url}/agmarknet/quantities",
                        "provider": "CEDA Data Portal API",
                        "state_id": state_id,
                        "district_id": district_id,
                        "district_name": district_name,
                        "commodity_id": commodity_id,
                        "market_id": row.get("market_id"),
                        "quantity_unit_verified": False,
                        "raw_response_fields": list(row.keys()),
                    },
                })
        return records

    @staticmethod
    def _positive(value: Any) -> float | None:
        try:
            number = float(str(value).replace(",", "").strip())
        except (TypeError, ValueError):
            return None
        return number if number > 0 else None


def fetch_telangana_ceda_portal_prices() -> list[dict[str, Any]]:
    return CedaPortalSource().fetch_prices(state_name=settings.ceda_state)


def fetch_telangana_ceda_portal_arrivals() -> list[dict[str, Any]]:
    return CedaPortalSource().fetch_quantities(state_name=settings.ceda_state)
