from __future__ import annotations

import logging
from typing import Any

import requests

from pricepath.config import settings

logger = logging.getLogger(__name__)


def deterministic_explanation(metrics: dict[str, Any]) -> str:
    commodity = metrics.get("commodity", "The selected commodity")
    pct = metrics.get("percentage_change")
    change = metrics.get("absolute_change")
    unit = metrics.get("base_unit", "unit")
    if pct is not None and change is not None:
        direction = "increased" if change > 0 else "decreased"
        return (
            f"{commodity} {direction} by {abs(float(change)):.2f} INR per {unit} "
            f"({abs(float(pct)):.2f}%) across the observed comparison window. "
            "This describes the measured price movement only. It does not identify a cause. "
            "Compare matched wholesale, mandi-arrival, weather and transport observations before attributing the change."
        )
    return (
        f"{commodity} has a price observation available. The current evidence is not sufficient "
        "to assign a root cause. Review the matched source, date, location, variety and unit before drawing a conclusion."
    )


def explain_with_ai(metrics: dict[str, Any]) -> dict[str, Any]:
    """Use local Ollama if configured; fall back to deterministic text if unavailable."""
    fallback = deterministic_explanation(metrics)
    if not settings.ollama_enabled:
        return {"mode": "deterministic_fallback", "explanation": fallback}
    prompt = (
        "You are an evidence-constrained economic data analyst. Explain only the supplied metrics. "
        "Do not invent causes, do not claim causation, and explicitly state what evidence is missing. "
        "Keep the answer under 120 words. Metrics JSON: " + str(metrics)
    )
    try:
        response = requests.post(
            f"{settings.ollama_base_url}/api/generate",
            json={"model": settings.ollama_model, "prompt": prompt, "stream": False},
            timeout=settings.ollama_timeout_seconds,
        )
        response.raise_for_status()
        text = str(response.json().get("response", "")).strip()
        if not text:
            raise ValueError("Ollama returned an empty response")
        return {"mode": "local_ollama", "explanation": text}
    except (requests.RequestException, ValueError, KeyError) as exc:
        logger.warning("Local AI explanation unavailable; using deterministic fallback: %s", exc)
        return {"mode": "deterministic_fallback", "explanation": fallback, "fallback_reason": str(exc)}
