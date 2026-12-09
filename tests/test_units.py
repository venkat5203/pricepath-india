from pricepath.sources.units import normalize_price


def test_kilogram_unit_is_preserved():
    value, unit, _ = normalize_price(48.59, "1 Kg")
    assert value == 48.59
    assert unit == "kg"


def test_wholesale_quintal_converts_to_kg():
    value, unit, note = normalize_price(4123.78, "100 Kg")
    assert round(value, 4) == 41.2378
    assert unit == "kg"
    assert "converted" in note


def test_grams_convert_to_per_kilogram():
    value, unit, _ = normalize_price(89.59, "100 gm")
    assert round(value, 2) == 895.90
    assert unit == "kg"
