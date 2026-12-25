import pytest

from pricepath.services.comparison import commodity_comparison


def test_holm_uses_full_predeclared_family(monkeypatch):
    def fake(commodity, geography, **kwargs):
        assert geography == "Telangana"
        assert kwargs == {"start_month": "2015-01", "end_month": "2023-03"}
        if commodity == "Missing":
            return {"status": "insufficient_data"}
        p = {"Onion": .01, "Tomato": .04}[commodity]
        return {"status": "nardl_result", "long_run": {"interpretable": True,
                "symmetry_wald_test": {"pvalue": p}}}
    monkeypatch.setattr("pricepath.services.comparison.estimate_nardl", fake)
    out = commodity_comparison(["Onion", "Tomato", "Missing"], "Telangana", "2015-01", "2023-03")
    assert out["family_size"] == 3
    assert out["results"][0]["holm_pvalue"] == pytest.approx(.03)
    assert out["results"][0]["reject_at_5pct"]
    assert out["results"][1]["holm_pvalue"] == pytest.approx(.08)
    assert not out["results"][1]["reject_at_5pct"]
    assert out["results"][2]["holm_pvalue"] is None
    with pytest.raises(ValueError):
        commodity_comparison(["Onion", "Onion"], "Telangana", "2015-01", "2023-03")
