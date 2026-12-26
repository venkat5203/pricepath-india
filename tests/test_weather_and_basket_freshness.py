from datetime import date
import pandas as pd
from pricepath.services import analytics
from pricepath.sources.weather import parse_weather

def test_weather_parser_refuses_unknown_units_and_does_not_fill_missing():
    payload={"geometry":{"coordinates":[78.49,17.38,0]},
             "parameters":{"T2M":{"units":"C"},"PRECTOTCORR":{"units":"mm/day"}},
             "properties":{"parameter":{"T2M":{"202002":25,"202003":-999},"PRECTOTCORR":{"202002":2,"202003":-999}}}}
    rows=parse_weather(payload,"Hyderabad",2020,2020)
    assert len(rows)==12
    assert rows[1]["precipitation_monthly_mm"]==58
    assert rows[2]["temperature_c"] is None
    assert rows[2]["status"]=="incomplete"
    assert rows[1]["context_location"]=="Hyderabad"
    payload["parameters"]["PRECTOTCORR"]["units"]="cm"
    import pytest
    with pytest.raises(ValueError):parse_weather(payload,"Hyderabad",2020,2020)

def test_public_basket_rejects_wholly_stale_and_future_reports(monkeypatch):
    row={"commodity":"Rice","price_type":"retail","geography":"India","price_value":30,
         "source":"DOCA_PRICE_MONITORING","market_level":"national_average","base_unit":"kg","quality_status":"valid"}
    frame=pd.DataFrame([{**row,"observed_date":"2026-12-01"},{**row,"observed_date":"2027-01-01"}])
    monkeypatch.setattr(analytics,"load_prices",lambda **kwargs:frame)
    result=analytics.household_basket_impact({"Rice":2},"India",comparison_days=7,as_of_date="2026-12-25")
    assert result["status"]=="no_data"

def test_public_basket_rejects_incompatible_sources(monkeypatch):
    frame=pd.DataFrame([{"commodity":"Rice","price_type":"retail","geography":"India","price_value":30,
         "source":"IDP_DOCA_HISTORICAL","market_level":"state_average","base_unit":"kg","quality_status":"valid",
         "observed_date":"2026-12-24"}])
    monkeypatch.setattr(analytics,"load_prices",lambda **kwargs:frame)
    assert analytics.household_basket_impact({"Rice":2},"India",as_of_date="2026-12-25")["status"]=="no_data"
