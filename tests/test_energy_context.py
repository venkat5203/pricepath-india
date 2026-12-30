import io

import pandas as pd
import pytest

from pricepath.sources.energy import parse_pink_sheet


def wb(unit="($/bbl)", duplicate=False):
    rows = [["World Bank Pink Sheet", None], [None, "Crude oil, average"], [None, unit],
            ["2020M01", 59.2], ["2020M02", "..."], ["2020M03", 0], ["2020M04", 25]]
    if duplicate:
        rows.append(["2020M01", 42])
    out = io.BytesIO()
    pd.DataFrame(rows).to_excel(out, sheet_name="Monthly Prices", index=False, header=False)
    return out.getvalue()


def test_context_preserves_missing_months_and_units():
    result = parse_pink_sheet(wb(), 2020, 2020)
    rows = result["rows"]
    assert len(rows) == 12
    assert [r["price"] for r in rows[:4]] == [59.2, None, None, 25.0]
    assert rows[0]["unit"] == "nominal USD/barrel"
    assert rows[0]["context_geography"] == "World"
    assert rows[-1]["status"] == "unavailable"
    assert len(result["workbook_sha256"]) == 64


def test_refuse_wrong_unit_and_duplicate_month():
    with pytest.raises(ValueError):
        parse_pink_sheet(wb("$/kg"), 2020, 2020)
    with pytest.raises(ValueError):
        parse_pink_sheet(wb(duplicate=True), 2020, 2020)
