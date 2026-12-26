"""Compare predeclared commodities in the same monthly window, adjusting for multiple tests."""
from __future__ import annotations

from typing import Any

from statsmodels.stats.multitest import multipletests
from pricepath.services.econometrics import estimate_nardl


def commodity_comparison(
    commodities: list[str], geography: str, start_month: str, end_month: str,
) -> dict[str, Any]:
    if not commodities or len(set(commodities)) != len(commodities):
        raise ValueError("A nonempty, unique commodity list is required")
    results = []
    for commodity in commodities:
        model = estimate_nardl(commodity, geography, start_month=start_month, end_month=end_month)
        panel = model.get("panel", {})
        long_run = model.get("long_run", {})
        p = long_run.get("symmetry_wald_test", {}).get("pvalue")
        eligible = model.get("status") == "nardl_result" and long_run.get("interpretable") is True and p is not None
        results.append({
            "commodity": commodity, "status": model["status"],
            "reason": model.get("reason"), "matched_days": panel.get("matched_daily_observations"),
            "monthly_observations": panel.get("monthly_observations"), "observations_used": model.get("observations_used"),
            "bounds_status": model.get("bounds_test", {}).get("status"),
            "long_run_up": long_run.get("long_run_up"), "long_run_down": long_run.get("long_run_down"),
            "symmetry_pvalue": p, "interpretable": eligible, "holm_pvalue": None, "reject_at_5pct": None,
        })
    # Keep the entire predeclared family, treating unavailable tests conservatively as p=1.
    adjusted = multipletests([r["symmetry_pvalue"] if r["interpretable"] else 1.0 for r in results],
                            alpha=0.05, method="holm")
    for row, reject, value in zip(results, adjusted[0], adjusted[1]):
        if row["interpretable"]:
            row["holm_pvalue"] = float(value)
            row["reject_at_5pct"] = bool(reject)
    return {"geography": geography, "start_month": start_month, "end_month": end_month,
            "family_size": len(commodities), "results": results,
            "note": "Same predeclared date window for every commodity. Holm-adjusted long-run symmetry tests; unavailable tests retained in the family as p=1. Historical units remain provisional. Associations only; no proof of equality or causation."}
