"""NASA POWER monthly weather context; no claim of geographic equivalence with price records."""
from __future__ import annotations
from datetime import datetime, timezone
from calendar import monthrange
import math
from typing import Any
import requests

URL = "https://power.larc.nasa.gov/api/temporal/monthly/point"
# Public city-centre approximation, not a user location or a weather station.
LOCATIONS = {"Hyderabad": (17.38, 78.49)}
EXPECTED = {"T2M": "C", "PRECTOTCORR": "mm/day"}

def parse_weather(payload: dict[str, Any], location: str, start: int, end: int) -> list[dict]:
    lat, lon = LOCATIONS[location]
    coords = payload.get("geometry", {}).get("coordinates", [])
    if len(coords) < 2 or abs(float(coords[0])-lon)>0.01 or abs(float(coords[1])-lat)>0.01:
        raise ValueError("Unexpected returned weather coordinates")
    parameters = payload.get("parameters", {})
    values = payload.get("properties", {}).get("parameter", {})
    if any(parameters.get(key, {}).get("units") != unit for key, unit in EXPECTED.items()):
        raise ValueError("Unexpected NASA POWER units; conversion refused")
    rows=[]
    for year in range(start,end+1):
        for month in range(1,13):
            key=f"{year:04d}{month:02d}"
            obs={"month": f"{year:04d}-{month:02d}", "context_location": location,
                 "context_grain": "NASA POWER point/grid; not a state aggregate",
                 "latitude": lat, "longitude": lon, "source": "NASA POWER",
                 "temperature_c": None, "precipitation_mm_per_day": None, "precipitation_monthly_mm": None}
            for code, label in [("T2M","temperature_c"),("PRECTOTCORR","precipitation_mm_per_day")]:
                try:
                    value=float(values.get(code,{}).get(key))
                    if not math.isfinite(value) or value <= -999 or (code=="PRECTOTCORR" and value<0): continue
                    obs[label]=value
                except (TypeError, ValueError):
                    pass
            if obs["precipitation_mm_per_day"] is not None:
                obs["precipitation_monthly_mm"] = obs["precipitation_mm_per_day"]*monthrange(year,month)[1]
            obs["status"] = "complete" if all(obs[k] is not None for k in ("temperature_c","precipitation_mm_per_day")) else "incomplete"
            rows.append(obs)
    return rows

def fetch_weather(location: str, start: int, end: int) -> dict:
    if location not in LOCATIONS: raise ValueError("Choose a documented public context location")
    if not 1981 <= start <= end <= datetime.now(timezone.utc).year or end-start>30:
        raise ValueError("Invalid weather year range")
    lat, lon=LOCATIONS[location]
    params={"parameters":"T2M,PRECTOTCORR","community":"AG","latitude":lat,"longitude":lon,"format":"JSON","start":start,"end":end}
    response=requests.get(URL, params=params, timeout=(10,60))
    response.raise_for_status()
    rows=parse_weather(response.json(),location,start,end)
    return {"source": "NASA POWER", "source_url": response.url,
            "retrieved_at": datetime.now(timezone.utc).isoformat(), "rows":rows,
            "note":"Weather context is point/grid reanalysis, not an exact Telangana-wide average. It is not evidence by itself that weather caused a price movement."}
