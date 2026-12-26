"""Generate a source-controlled-format Power BI project from local observed exports.

Run from the repository root. Generated data is embedded only in ignored exports;
the report can be refreshed without external file paths. Native Desktop validation
and Save As PBIX remain required.
"""
from __future__ import annotations

import argparse
import csv
import json
import math
from pathlib import Path

ROOT_SCHEMA = "https://developer.microsoft.com/json-schemas/fabric/"
REPORT_SCHEMA = ROOT_SCHEMA + "item/report/definition/"
COMMODITIES = ("Onion", "Potato", "Tomato", "Rice")


def dump(path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, indent=2, ensure_ascii=False, allow_nan=False) + "\n", encoding="utf-8")


def read_csv(path):
    with path.open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def numeric(value):
    try:
        val = float(value)
        return val if math.isfinite(val) else None
    except (ValueError, TypeError):
        return None


def m_scalar(value):
    if value is None:
        return "null"
    if isinstance(value, str):
        return '"' + value.replace('"', '""') + '"'
    return str(value)


def table(name, fields, data, measures):
    # Columns are typed in M and in the TMSL model. Data values are local snapshots.
    m_types = {"string": "text", "double": "nullable number", "int64": "nullable number"}
    typed = ", ".join(f'{k} = {m_types[t]}' for k, t in fields)
    rows = ["  {" + ", ".join(m_scalar(x) for x in r) + "}" for r in data]
    expr = ["#table(type table [" + typed + "], {", ",\n".join(rows), "})"]
    return {"name": name, "columns": [{"name": k, "sourceColumn": k, "dataType": t, "summarizeBy": "none"} for k, t in fields],
            "measures": [{"name": label, "expression": expression, "formatString": fmt} for label, expression, fmt in measures],
            "partitions": [{"name": name, "mode": "import", "source": {"type": "m", "expression": expr}}]}


def field(table_name, name, kind):
    return {kind: {"Expression": {"SourceRef": {"Entity": table_name}}, "Property": name}}


def projection(table_name, name, kind):
    return {"field": field(table_name, name, kind), "queryRef": f"{table_name}.{name}", "nativeQueryRef": name, "active": True}


def visual(directory, name, position, visual_type, roles, title, table_name, sort_month=False):
    x, y, w, h, z = position
    query = {"queryState": {role: {"projections": [projection(table_name, n, k) for n, k in items]}
                            for role, items in roles.items()}}
    if sort_month:
        query["sortDefinition"] = {"sort": [{"field": field(table_name, "Month", "Column"), "direction": "Ascending"}]}
    vis = {"$schema": REPORT_SCHEMA + "visualContainer/2.9.0/schema.json",
           "name": name, "position": {"x": x, "y": y, "width": w, "height": h, "z": z, "tabOrder": z},
           "visual": {"visualType": visual_type, "query": query,
                      "visualContainerObjects": {"title": [{"properties": {"show": {"expr": {"Literal": {"Value": "true"}}},
                                                                            "text": {"expr": {"Literal": {"Value": "'" + title.replace("'", "''") + "'"}}}}}]}}}
    dump(directory / "visuals" / name / "visual.json", vis)


def page(directory, name, display):
    dest = directory / "pages" / name
    dump(dest / "page.json", {"$schema": REPORT_SCHEMA + "page/2.0.0/schema.json", "name": name,
                             "displayName": display, "displayOption": "FitToPage", "width": 1280, "height": 720})
    return dest


def generate(exports: Path, output: Path):
    if output.exists():
        raise FileExistsError(f"Choose a new output directory: {output}")
    price_rows = read_csv(exports / "expanded" / "monthly_matched_prices.csv")
    energy = read_csv(exports / "energy_context.csv")
    weather = read_csv(exports / "weather_context.csv")
    comparison = json.loads((exports / "expanded" / "research_comparison.json").read_text(encoding="utf-8"))
    months = [f"{year}-{month:02d}" for year in range(2015, 2024) for month in range(1, 13)]
    output.mkdir(parents=True)
    report = output / "PRICEPATH.Report"
    model = output / "PRICEPATH.SemanticModel"
    definition = report / "definition"
    dump(output / "PRICEPATH.pbip", {"$schema": ROOT_SCHEMA + "pbip/pbipProperties/1.0.0/schema.json",
         "version": "1.0", "artifacts": [{"report": {"path": "PRICEPATH.Report"}}], "settings": {"enableAutoRecovery": True}})
    dump(model / "definition.pbism", {"$schema": ROOT_SCHEMA + "item/semanticModel/definitionProperties/1.0.0/schema.json",
         "version": "4.2", "settings": {"qnaEnabled": False}})
    dump(report / "definition.pbir", {"$schema": ROOT_SCHEMA + "item/report/definitionProperties/2.0.0/schema.json",
         "version": "4.0", "datasetReference": {"byPath": {"path": "../PRICEPATH.SemanticModel"}}})
    dump(definition / "version.json", {"$schema": REPORT_SCHEMA + "versionMetadata/1.0.0/schema.json", "version": "2.0.0"})
    dump(definition / "report.json", {"$schema": REPORT_SCHEMA + "report/3.0.0/schema.json", "themeCollection": {}})
    tables, pages = [], []
    for commodity in COMMODITIES:
        prices = [r for r in price_rows if r["commodity"] == commodity and r["geography"] == "Telangana"]
        if not prices or len({r["month"] for r in prices}) != len(prices) or any(r["base_unit"] != "kg" or r["market_level"] != "state_average" or r["source"] != "IDP_DOCA_HISTORICAL" for r in prices):
            raise ValueError(f"Missing, duplicated or incompatible prices: {commodity}")
        lookup = {r["month"]: r for r in prices}
        data = []
        for month in months:
            r = lookup.get(month, {})
            days = numeric(r.get("matched_days"))
            data.append([month, numeric(r.get("retail_price")), numeric(r.get("wholesale_price")),
                         numeric(r.get("retail_wholesale_gap")), int(days) if days is not None else 0])
        fields = [("Month", "string"), ("Retail", "double"), ("Wholesale", "double"), ("Gap", "double"), ("MatchedDays", "int64")]
        measures = [(f"{label} INR per kg", f"AVERAGE('{commodity}'[{col}])", "0.00") for label,col in [("Retail","Retail"),("Wholesale","Wholesale"),("Price gap","Gap")]]
        measures.append(("Matched days", f"SUM('{commodity}'[MatchedDays])", "0"))
        tables.append(table(commodity, fields, data, measures))
        page_name = commodity.lower()
        pages.append(page_name)
        dest = page(definition, page_name, f"{commodity} | Telangana | provisional units")
        visual(dest, "retail_wholesale", (24,24,1232,340,1000), "lineChart",
               {"Category":[("Month","Column")],"Y":[("Retail INR per kg","Measure"),("Wholesale INR per kg","Measure")]},
               "Observed monthly price means | INR/kg | no interpolation in source", commodity, True)
        visual(dest, "coverage", (24,384,600,310,2000), "clusteredColumnChart",
               {"Category":[("Month","Column")],"Y":[("Matched days","Measure")]}, "Matched days | zero = no matched observation", commodity, True)
        visual(dest, "gap", (644,384,612,310,3000), "lineChart",
               {"Category":[("Month","Column")],"Y":[("Price gap INR per kg","Measure")]}, "Retail minus wholesale | not profit", commodity, True)
    for name, rows, source_key, unit, measure in [
        ("WorldCrude", energy, "price", "USD/barrel", "Global crude USD per barrel"),
        ("HyderabadRain", weather, "precipitation_monthly_mm", "mm/month", "Hyderabad point rainfall mm"),
        ("HyderabadTemperature", weather, "temperature_c", "C", "Hyderabad point temperature C")]:
        if len({r["month"] for r in rows}) != len(rows):
            raise ValueError(f"Duplicate months in {name}")
        lookup = {r["month"]: r for r in rows}
        data = [[month, numeric(lookup.get(month, {}).get(source_key))] for month in months]
        tables.append(table(name, [("Month","string"),("Value","double")], data,
                            [(measure, f"AVERAGE('{name}'[Value])", "0.00")]))
    pages.append("context")
    dest = page(definition, "context", "Context | distinct geography | not causal")
    for table_name, name, title, y in [
        ("WorldCrude","Global crude USD per barrel","World Bank global crude | nominal USD/barrel | not Indian diesel",24),
        ("HyderabadRain","Hyderabad point rainfall mm","NASA POWER Hyderabad point | monthly precipitation mm",250),
        ("HyderabadTemperature","Hyderabad point temperature C","NASA POWER Hyderabad point | monthly temperature C",476)]:
        visual(dest, table_name, (24,y,1232,210,y*100), "lineChart",
               {"Category":[("Month","Column")],"Y":[(name,"Measure")]}, title, table_name, True)
    # Add model result table, with noninterpretable values retained as blanks.
    data = [[r["commodity"], r["status"], r["long_run_up"], r["long_run_down"], r["holm_pvalue"], r["monthly_observations"]]
            for r in comparison["results"]]
    tables.append(table("ModelResults", [("Commodity","string"),("Status","string"),("Rise","double"),("Fall","double"),("HolmP","double"),("Months","int64")], data,
                        [("Rising elasticity","AVERAGE(ModelResults[Rise])","0.0000"),
                         ("Falling elasticity","AVERAGE(ModelResults[Fall])","0.0000"),
                         ("Holm adjusted p","AVERAGE(ModelResults[HolmP])","0.0000")]))
    pages.append("research")
    dest = page(definition, "research", "Exploratory NARDL | Jan 2015 to Mar 2023")
    visual(dest, "elasticity", (24,24,1232,370,1000), "clusteredBarChart",
           {"Category":[("Commodity","Column")],"Y":[("Rising elasticity","Measure"),("Falling elasticity","Measure")]},
           "Long-run price association | Potato unsuitable; no causal inference", "ModelResults")
    visual(dest, "pvalues", (24,414,1232,280,2000), "clusteredBarChart",
           {"Category":[("Commodity","Column")],"Y":[("Holm adjusted p","Measure")]},
           "Holm-adjusted symmetry p-values | none rejected at 5%; not proof of equality", "ModelResults")
    dump(definition / "pages" / "pages.json", {"$schema": REPORT_SCHEMA + "pagesMetadata/1.0.0/schema.json", "pageOrder": pages, "activePageName": pages[0]})
    dump(model / "model.bim", {"name": "PRICEPATH", "compatibilityLevel": 1600,
         "model": {"culture": "en-US", "defaultPowerBIDataSourceVersion": "powerBI_V3", "tables": tables}})
    (output / "README.txt").write_text("Open PRICEPATH.pbip in Power BI Desktop, refresh imported snapshot tables and Save As PBIX. Historical units remain provisional. Embedded exports are observed snapshots, not live prices. See source repo docs and case study. Native rendering is not yet verified.\n", encoding="utf-8")
    return output / "PRICEPATH.pbip"


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--exports", type=Path, default=Path("exports"))
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    print(generate(args.exports, args.output))
