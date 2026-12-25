"""Procurement quote comparison. User-entered quotes; no orders or market-price claims."""
from __future__ import annotations

from datetime import date, timedelta
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from typing import Any

CENT = Decimal("0.01")
UNITS = {"kg", "litre", "piece", "dozen"}


def _number(value: Any) -> Decimal:
    if isinstance(value, bool):
        raise ValueError("Expected a number")
    try:
        number = Decimal(str(value))
    except (InvalidOperation, TypeError, ValueError) as exc:
        raise ValueError("Expected a number") from exc
    if not number.is_finite() or number < 0 or number > Decimal("1000000000"):
        raise ValueError("Number outside supported range")
    return number


def _money(value: Decimal) -> str:
    return str(value.quantize(CENT, rounding=ROUND_HALF_UP))


def compare_quotes(
    requirement: dict[str, Any], quotes: list[dict[str, Any]], *,
    as_of: date, max_age_days: int = 7,
) -> dict[str, Any]:
    """Rank complete, comparable user quotes for one specified requirement."""
    if not 0 <= max_age_days <= 30:
        raise ValueError("Quote age must be between 0 and 30 days")
    dimensions = ("commodity", "specification", "geography", "unit")
    wanted = {key: str(requirement.get(key) or "").strip().casefold() for key in dimensions}
    if not all(wanted.values()) or wanted["unit"] not in UNITS:
        raise ValueError("Specify commodity, exact grade/cut, delivery area and supported unit")
    quantity = _number(requirement.get("quantity"))
    if quantity <= 0:
        raise ValueError("Required quantity must be positive")
    if len(quotes) > 100:
        raise ValueError("At most 100 quotes per comparison")
    valid, excluded = [], []
    seen_refs = set()
    for index, quote in enumerate(quotes, 1):
        reference = str(quote.get("reference") or "").strip()
        supplier = str(quote.get("supplier") or "").strip()
        reason = None
        if not reference or not supplier:
            reason = "Supplier and quote reference required"
        elif reference.casefold() in seen_refs:
            reason = "Duplicate quote reference"
        else:
            seen_refs.add(reference.casefold())
        if not reason and quote.get("currency") != "INR":
            reason = "Only explicitly INR-denominated quotes can be compared"
        if not reason and any(str(quote.get(key) or "").strip().casefold() != wanted[key] for key in dimensions):
            reason = "Product, specification, delivery area or unit mismatch"
        if not reason:
            try:
                observed = date.fromisoformat(str(quote.get("quote_date")))
                expiry = date.fromisoformat(str(quote.get("valid_until")))
                if expiry < observed or expiry < as_of:
                    reason = "Quote expired or inconsistent dates"
                elif observed > as_of or observed < as_of - timedelta(days=max_age_days):
                    reason = "Quote is future-dated or too old"
                unit_price = _number(quote.get("unit_price"))
                delivery = _number(quote.get("delivery_fee"))
                taxes = _number(quote.get("additional_tax"))
                other = _number(quote.get("other_fee"))
                capacity = _number(quote.get("available_quantity"))
                minimum = _number(quote.get("minimum_quantity"))
                if not reason and (unit_price <= 0 or minimum > quantity or capacity < quantity):
                    reason = "Insufficient capacity, minimum-order mismatch or nonpositive price"
            except (ValueError, TypeError):
                reason = "Missing or invalid price, fee, capacity or date"
        if reason:
            excluded.append({"row": index, "supplier": supplier, "reference": reference, "reason": reason})
            continue
        subtotal = unit_price * quantity
        delivered = subtotal + delivery + taxes + other
        valid.append({"row": index, "supplier": supplier, "reference": reference,
                      "quote_date": observed.isoformat(), "valid_until": expiry.isoformat(),
                      "quantity": str(quantity), "unit": wanted["unit"], "unit_price_inr": _money(unit_price),
                      "subtotal_inr": _money(subtotal), "delivery_fee_inr": _money(delivery),
                      "additional_tax_inr": _money(taxes), "other_fee_inr": _money(other),
                      "delivered_total_inr": _money(delivered), "delivered_unit_cost_inr": _money(delivered / quantity)})
    valid.sort(key=lambda row: (Decimal(row["delivered_total_inr"]), row["row"]))
    if valid:
        lowest = Decimal(valid[0]["delivered_total_inr"])
        for row in valid:
            row["difference_from_lowest_inr"] = _money(Decimal(row["delivered_total_inr"]) - lowest)
    return {"status": "comparable" if valid else "unavailable", "as_of": as_of.isoformat(),
            "requirement": {**wanted, "quantity": str(quantity)}, "ranked_quotes": valid,
            "excluded_quotes": excluded, "lowest_tied_count": sum(row["difference_from_lowest_inr"] == "0.00" for row in valid),
            "note": "User-entered quotes, not observed public market prices. Ranking is a cost comparison only; independently confirm specification, quality, fees, availability and validity. No order is placed."}
