from __future__ import annotations

import logging
import re
from datetime import date, datetime, timedelta, timezone
from typing import Any

import requests

from pricepath.config import settings

logger = logging.getLogger(__name__)


def _walk_dicts(value: Any):
    if isinstance(value, dict):
        yield value
        for child in value.values():
            yield from _walk_dicts(child)
    elif isinstance(value, list):
        for child in value:
            yield from _walk_dicts(child)


def _find_rows(payload: Any) -> list[dict[str, Any]]:
    """Find the largest list of row dictionaries in known CEDA response envelopes."""
    if isinstance(payload, list) and all(isinstance(x, dict) for x in payload):
        return payload
    candidates: list[list[dict[str, Any]]] = []
    for item in _walk_dicts(payload):
        for key, value in item.items():
            if str(key).casefold() in {"data", "results", "records", "items"}:
                if isinstance(value, list) and value and all(isinstance(x, dict) for x in value):
                    candidates.append(value)
    if not candidates:
        for item in _walk_dicts(payload):
            for value in item.values():
                if isinstance(value, list) and value and all(isinstance(x, dict) for x in value):
                    candidates.append(value)
    return max(candidates, key=len) if candidates else []


def _normal_key(value: Any) -> str:
    return re.sub(r"[^a-z0-9]+", "_", str(value).casefold()).strip("_")


def _key(row: dict[str, Any], choices: tuple[str, ...]) -> Any:
    lookup = {_normal_key(k): v for k, v in row.items()}
    for choice in choices:
        value = lookup.get(_normal_key(choice))
        if value not in (None, ""):
            return value
    return None


def _items(payload: Any) -> list[dict[str, Any]]:
    return _find_rows(payload)


def _number(value: Any) -> float | None:
    if value is None or str(value).strip() in {"", "-", "--", "NA", "N/A", "null"}:
        return None
    try:
        result = float(str(value).replace(",", "").strip())
    except (TypeError, ValueError):
        return None
    return result if result > 0 else None


class CedaAgmarknetSource:
    """Adapter for CEDA Ashoka's public legacy Agmarknet API.

    Endpoint contract:
      GET /states
      GET /commodities
      POST /prices
      POST /quantities

    The endpoint is a daily market-data source, not an exchange tick feed. The
    live legacy API returns `census_state_*`, `commodity_disp_name`, `t`, `cmdty`,
    `p_modal`, `p_min`, `p_max` and `qty`. The `map` chart type supplies the
    district-level daily series used by this adapter.
    """

    STATE_ID_FALLBACKS = {"telangana": 36}

    def __init__(self, base_url: str | None = None, timeout: int = 45):
        self.base_url = (base_url or settings.ceda_base_url).rstrip("/")
        self.timeout = timeout
        self.session = requests.Session()
        self.session.headers.update({
            "User-Agent": "PRICEPATH-India/0.2 public research client",
            "Accept": "application/json, text/plain, */*",
            "Content-Type": "application/json",
        })

    def _get(self, endpoint: str, params: dict[str, Any] | None = None) -> Any:
        response = self.session.get(
            f"{self.base_url}/{endpoint.lstrip('/')}", params=params, timeout=self.timeout
        )
        response.raise_for_status()
        return response.json()

    def _post(self, endpoint: str, payload: dict[str, Any]) -> Any:
        response = self.session.post(
            f"{self.base_url}/{endpoint.lstrip('/')}", json=payload, timeout=self.timeout
        )
        response.raise_for_status()
        return response.json()

    def fetch_state_id(self, state_name: str) -> int:
        rows = _items(self._get("states"))
        for row in rows:
            name = str(_key(row, ("state", "state_name", "census_state_name", "name", "label")) or "")
            identifier = _key(row, ("state_id", "census_state_id", "id", "census_id"))
            if name.casefold() == state_name.casefold() and identifier is not None:
                return int(identifier)
        fallback = self.STATE_ID_FALLBACKS.get(state_name.casefold())
        if fallback is not None:
            logger.warning("CEDA state metadata did not include %s; using documented state ID %s", state_name, fallback)
            return fallback
        raise ValueError(f"State '{state_name}' was not found in CEDA state metadata")

    def fetch_commodity_ids(self, wanted: tuple[str, ...]) -> dict[str, int]:
        rows = _items(self._get("commodities"))
        entries: list[tuple[str, int]] = []
        for row in rows:
            name = str(_key(row, ("commodity", "commodity_name", "commodity_disp_name", "name", "display_name")) or "").strip()
            identifier = _key(row, ("commodity_id", "id"))
            if name and identifier is not None:
                entries.append((name, int(identifier)))

        found: dict[str, int] = {}
        for target in wanted:
            exact = [(name, identifier) for name, identifier in entries if name.casefold() == target.casefold()]
            if len(exact) == 1:
                found[target] = exact[0][1]
                continue
            # Only accept a partial match when it is unique; "Rice" must not silently
            # resolve to "Broken Rice" when multiple related names exist.
            partial = [(name, identifier) for name, identifier in entries
                       if target.casefold() in name.casefold()]
            if len(partial) == 1:
                found[target] = partial[0][1]
            elif len(partial) > 1:
                logger.warning("Ambiguous CEDA commodity '%s': %s; skipping automatic match", target,
                               [name for name, _ in partial[:8]])
        return found

    @staticmethod
    def _as_date(value: Any) -> str | None:
        if value is None:
            return None
        text = str(value).strip()
        if text.isdigit() and len(text) in {10, 13}:
            try:
                epoch = int(text) / (1000 if len(text) == 13 else 1)
                return datetime.fromtimestamp(epoch, tz=timezone.utc).date().isoformat()
            except (OverflowError, OSError, ValueError):
                return None
        for fmt in ("%Y-%m-%d", "%d-%m-%Y", "%d/%m/%Y", "%Y-%m-%dT%H:%M:%S", "%Y-%m-%dT%H:%M:%S.%f"):
            try:
                return datetime.strptime(text[:26], fmt).date().isoformat()
            except ValueError:
                continue
        match = re.search(r"(\d{4}-\d{2}-\d{2})", text)
        return match.group(1) if match else None

    def _request_payload(self, state_id: int, commodity_id: int, start: date, end: date,
                         chart_type: str) -> dict[str, Any]:
        return {
            "state_id": state_id,
            "commodity_id": commodity_id,
            "district_id": 0,
            "calculation_type": "d",
            "chart_type": chart_type,
            "start_date": datetime.combine(start, datetime.min.time(), tzinfo=timezone.utc).isoformat().replace("+00:00", "Z"),
            "end_date": datetime.combine(end, datetime.min.time(), tzinfo=timezone.utc).isoformat().replace("+00:00", "Z"),
        }

    @staticmethod
    def _geography(row: dict[str, Any], state_name: str) -> tuple[str, str, str, str]:
        district = str(_key(row, ("district", "district_name")) or "").strip()
        market = str(_key(row, ("market", "market_name", "mandi", "marketname", "mkt")) or "").strip()
        market_id = _key(row, ("market_id", "marketid", "mkt_id"))
        variety = str(_key(row, ("variety", "variety_name")) or "").strip()
        if not market and market_id not in (None, ""):
            market = f"Market ID {market_id}"
        if market:
            level = "mandi_market"
        elif district:
            level = "district_aggregate"
        else:
            level = "state_aggregate"
        geography = ", ".join(x for x in (state_name, district, market, f"Variety {variety}" if variety else "") if x)
        return geography, level, district, market

    def fetch_prices(
        self,
        commodity_ids: dict[str, int],
        state_name: str = "Telangana",
        start_date: date | None = None,
        end_date: date | None = None,
    ) -> list[dict[str, Any]]:
        state_id = self.fetch_state_id(state_name)
        start = start_date or (date.today() - timedelta(days=settings.ceda_lookback_days))
        end = end_date or date.today()
        output: list[dict[str, Any]] = []
        for commodity, commodity_id in commodity_ids.items():
            payload = self._request_payload(state_id, commodity_id, start, end, "map")
            rows = _items(self._post("prices", payload))
            for row in rows:
                observed = self._as_date(_key(row, ("date", "reported_date", "arrival_date", "market_date", "price_date", "t")))
                modal = _number(_key(row, ("modal_price", "modalprice", "p_modal", "modal", "modal_rate", "price")))
                if observed is None or modal is None:
                    continue
                geography, market_level, district, market = self._geography(row, state_name)
                variety = str(_key(row, ("variety", "variety_name")) or "").strip()
                min_price = _number(_key(row, ("min_price", "p_min", "minprice")))
                max_price = _number(_key(row, ("max_price", "p_max", "maxprice")))
                output.append({
                    "source": "CEDA_AGMARKNET",
                    "source_record_id": f"ceda:{state_id}:{commodity_id}:{district}:{market}:{variety}:{observed}",
                    "observed_date": observed,
                    "commodity": commodity,
                    "geography": geography,
                    "price_type": "mandi_modal",
                    "price_value": modal / 100.0,
                    "base_unit": "kg",
                    "source_unit": "INR/quintal (source modal price; normalized to INR/kg)",
                    "market_level": market_level,
                    "is_simulated": False,
                    "quality_status": "valid",
                    "quality_notes": "CEDA/AGMARKNET modal price divided by 100 to normalize INR/quintal to INR/kg.",
                    "metadata": {
                        "source_url": f"{self.base_url}/prices",
                        "state_id": state_id,
                        "commodity_id": commodity_id,
                        "raw_commodity": _key(row, ("commodity", "commodity_name", "cmdty")),
                        "district": district or None,
                        "market": market or None,
                        "variety": variety or None,
                        "modal_price_source_unit": modal,
                        "minimum_price_inr_per_kg": min_price / 100 if min_price is not None else None,
                        "maximum_price_inr_per_kg": max_price / 100 if max_price is not None else None,
                        "raw_response_fields": list(row.keys()),
                    },
                })
        return output

    def fetch_quantities(
        self,
        commodity_ids: dict[str, int],
        state_name: str = "Telangana",
        start_date: date | None = None,
        end_date: date | None = None,
    ) -> list[dict[str, Any]]:
        """Fetch arrivals as a separate measure; never store quantities as prices."""
        state_id = self.fetch_state_id(state_name)
        start = start_date or (date.today() - timedelta(days=settings.ceda_lookback_days))
        end = end_date or date.today()
        output: list[dict[str, Any]] = []
        for commodity, commodity_id in commodity_ids.items():
            payload = self._request_payload(state_id, commodity_id, start, end, "map")
            rows = _items(self._post("quantities", payload))
            for row in rows:
                observed = self._as_date(_key(row, ("date", "reported_date", "arrival_date", "market_date", "t")))
                quantity = _number(_key(row, ("arrival_qty", "arrivals", "arrival_quantity", "quantity", "qty", "q")))
                if observed is None or quantity is None:
                    continue
                geography, market_level, district, market = self._geography(row, state_name)
                source_unit = str(_key(row, ("unit", "arrival_unit", "quantity_unit", "unit_name"))
                                  or "source-reported unit not exposed")
                variety = str(_key(row, ("variety", "variety_name")) or "").strip()
                output.append({
                    "source": "CEDA_AGMARKNET",
                    "source_record_id": f"ceda-arrival:{state_id}:{commodity_id}:{district}:{market}:{variety}:{observed}",
                    "observed_date": observed,
                    "commodity": commodity,
                    "geography": geography,
                    "quantity_value": quantity,
                    "source_unit": source_unit,
                    "market_level": market_level,
                    "is_simulated": False,
                    "metadata": {
                        "source_url": f"{self.base_url}/quantities",
                        "state_id": state_id,
                        "commodity_id": commodity_id,
                        "district": district or None,
                        "market": market or None,
                        "variety": variety or None,
                        "unit_verified": source_unit != "source-reported unit not exposed",
                        "raw_response_fields": list(row.keys()),
                    },
                })
        return output


def _resolve_commodity_ids(adapter: CedaAgmarknetSource) -> dict[str, int]:
    commodity_ids = adapter.fetch_commodity_ids(settings.ceda_commodities)
    if not commodity_ids:
        raise RuntimeError("CEDA returned no unambiguous commodity IDs for the configured list")
    return commodity_ids


def fetch_telangana_agmarknet() -> list[dict[str, Any]]:
    if not settings.ceda_enabled:
        return []
    adapter = CedaAgmarknetSource()
    commodity_ids = _resolve_commodity_ids(adapter)
    return adapter.fetch_prices(commodity_ids, state_name=settings.ceda_state)


def fetch_telangana_agmarknet_arrivals() -> list[dict[str, Any]]:
    if not settings.ceda_enabled or not settings.ceda_arrivals_enabled:
        return []
    adapter = CedaAgmarknetSource()
    commodity_ids = _resolve_commodity_ids(adapter)
    return adapter.fetch_quantities(commodity_ids, state_name=settings.ceda_state)
