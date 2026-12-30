"""Read the World Bank Pink Sheet global crude oil benchmark, not local fuel prices."""
from __future__ import annotations

import hashlib
import io
import math
import re
from datetime import datetime, timezone
from typing import Any

import pandas as pd
import requests

SOURCE_URL = "https://thedocs.worldbank.org/en/doc/74e8be41ceb20fa0da750cda2f6b9e4e-0050012026/related/CMO-Historical-Data-Monthly.xlsx"
DOCUMENTATION = "https://www.worldbank.org/en/research/commodity-markets"
SERIES = "Crude oil, average"


def parse_pink_sheet(content: bytes, start_year: int, end_year: int) -> dict[str, Any]:
    if not 1960 <= start_year <= end_year <= 2100:
        raise ValueError("Invalid year range")
    frame = pd.read_excel(io.BytesIO(content), sheet_name="Monthly Prices", header=None)
    matches = [(int(i), int(j)) for i, row in frame.head(12).iterrows()
               for j, value in row.items() if isinstance(value, str) and value.strip() == SERIES]
    if len(matches) != 1:
        raise ValueError("Global crude benchmark field missing or ambiguous")
    header, column = matches[0]
    if str(frame.iloc[header + 1, column]).strip() != "($/bbl)":
        raise ValueError("Unexpected crude benchmark unit; refusing conversion")
    values = {}
    for _, row in frame.iloc[header + 2:].iterrows():
        match = re.fullmatch(r"(\d{4})M(0[1-9]|1[0-2])", str(row.iloc[0]).strip())
        if not match:
            continue
        year, month = int(match[1]), int(match[2])
        if not start_year <= year <= end_year:
            continue
        key = f"{year:04d}-{month:02d}"
        if key in values:
            raise ValueError(f"Duplicate benchmark month {key}")
        try:
            price = float(row.iloc[column])
            if not math.isfinite(price) or price <= 0:
                price = None
        except (ValueError, TypeError):
            price = None
        values[key] = price
    rows = []
    for year in range(start_year, end_year + 1):
        for month in range(1, 13):
            key = f"{year:04d}-{month:02d}"
            price = values.get(key)
            rows.append({"month": key, "context_geography": "World", "series": SERIES,
                         "source": "World Bank Pink Sheet", "unit": "nominal USD/barrel",
                         "price": price, "status": "observed" if price is not None else "unavailable"})
    return {"source_url": SOURCE_URL, "documentation": DOCUMENTATION,
            "workbook_sha256": hashlib.sha256(content).hexdigest(),
            "retrieved_at_utc": datetime.now(timezone.utc).isoformat(),
            "note": "Global crude-oil benchmark in nominal USD/barrel. Not an Indian pump-diesel or freight quote, no FX conversion or causal attribution. Missing months are not imputed.",
            "rows": rows}


def fetch_energy_context(start_year: int, end_year: int) -> dict:
    response = requests.get(SOURCE_URL, timeout=45)
    response.raise_for_status()
    return parse_pink_sheet(response.content, start_year, end_year)
