from __future__ import annotations

import re


def normalize_price(raw_value: float, source_unit: str) -> tuple[float, str, str]:
    """Convert published unit prices to a comparable per-kg/litre/dozen basis.

    Returns (normalized_price, base_unit, conversion_note). Unknown units are preserved.
    """
    unit = source_unit.lower().replace("₹", "rs").replace(".", " ")
    match = re.search(r"(\d+(?:\.\d+)?)\s*(kg|kgs|kilogram|gm|gms|gram|ltr|litre|liter|dozen)", unit)
    if not match:
        return float(raw_value), source_unit.strip() or "unit", "No unit conversion applied"

    quantity = float(match.group(1))
    token = match.group(2)
    if token in {"kg", "kgs", "kilogram"}:
        factor, base = quantity, "kg"
    elif token in {"gm", "gms", "gram"}:
        factor, base = quantity / 1000.0, "kg"
    elif token in {"ltr", "litre", "liter"}:
        factor, base = quantity, "litre"
    else:
        factor, base = quantity, "dozen"

    normalized = float(raw_value) / factor
    note = f"{raw_value:g} per {source_unit} converted to {normalized:.4f} per {base}"
    return normalized, base, note
