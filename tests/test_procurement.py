from datetime import date

import pytest

from pricepath.services.procurement import compare_quotes


AS_OF = date(2026, 12, 25)
REQ = {"commodity": "Onion", "specification": "Grade A", "geography": "Hyderabad",
       "unit": "kg", "quantity": 20}
BASE = {**REQ, "supplier": "Supplier A", "reference": "Q1", "currency": "INR",
        "quote_date": "2026-12-24", "valid_until": "2026-12-26", "unit_price": 40,
        "minimum_quantity": 10, "available_quantity": 50, "delivery_fee": 100,
        "additional_tax": 0, "other_fee": 0}


def test_delivered_cost_not_unit_price_and_tie():
    quotes = [BASE, {**BASE, "supplier": "B", "reference": "Q2", "unit_price": 43, "delivery_fee": 0},
              {**BASE, "supplier": "C", "reference": "Q3", "unit_price": 42, "delivery_fee": 20}]
    result = compare_quotes(REQ, quotes, as_of=AS_OF)
    assert [r["supplier"] for r in result["ranked_quotes"]] == ["B", "C", "Supplier A"]
    assert result["lowest_tied_count"] == 2
    assert result["ranked_quotes"][-1]["difference_from_lowest_inr"] == "40.00"


@pytest.mark.parametrize("changes", [
    {"unit": "quintal"}, {"specification": "Grade B"}, {"geography": "India"}, {"currency": "USD"},
    {"quote_date": "2026-12-17"}, {"quote_date": "2026-12-26"}, {"valid_until": "2026-12-24"},
    {"minimum_quantity": 21}, {"available_quantity": 19}, {"delivery_fee": None},
    {"additional_tax": -1}, {"unit_price": "NaN"}, {"unit_price": 0}, {"reference": ""},
])
def test_ineligible_quotes_not_ranked(changes):
    result = compare_quotes(REQ, [{**BASE, **changes}], as_of=AS_OF)
    assert result["status"] == "unavailable"
    assert len(result["excluded_quotes"]) == 1


def test_duplicate_and_bad_requirement():
    result = compare_quotes(REQ, [BASE, BASE], as_of=AS_OF)
    assert len(result["ranked_quotes"]) == len(result["excluded_quotes"]) == 1
    with pytest.raises(ValueError):
        compare_quotes({**REQ, "quantity": 0}, [BASE], as_of=AS_OF)
