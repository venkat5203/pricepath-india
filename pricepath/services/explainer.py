from __future__ import annotations

import json
import logging
from typing import Any

import requests

from pricepath.config import settings

logger = logging.getLogger(__name__)


def deterministic_explanation(metrics: dict[str, Any]) -> str:
    commodity = metrics.get("commodity", "The selected commodity")
    unit = metrics.get("base_unit", "unit")
    recent = metrics.get("recent_comparison")
    if recent and recent.get("percentage_change") is not None:
        pct = float(recent["percentage_change"])
        change = float(recent["absolute_change"])
        direction = "increased" if change > 0 else "decreased" if change < 0 else "did not change"
        movement = (
            f"The latest {commodity.lower()} report is ₹{float(recent['latest_price']):.2f} per {unit} "
            f"on {recent['latest_date']}, {direction} by {abs(pct):.1f}% since "
            f"{recent['previous_date']}."
        )
    else:
        pct = metrics.get("percentage_change")
        change = metrics.get("absolute_change")
        start_date = metrics.get("earliest_date", "the first available date")
        end_date = metrics.get("latest_date", "the latest available date")
        if pct is not None and change is not None:
            direction = "increased" if float(change) > 0 else "decreased" if float(change) < 0 else "did not change"
            movement = (
                f"{commodity} {direction} by ₹{abs(float(change)):.2f} per {unit} "
                f"({abs(float(pct)):.1f}%) from {start_date} to {end_date}."
            )
        else:
            movement = f"A {commodity.lower()} price report is available for {end_date}."
    age = metrics.get("observation_age_days")
    if age is not None and int(age) > 45:
        return (
            movement + f" The latest matching report is {int(age)} days old, so it cannot reliably explain today's shop price."
        )
    peers = metrics.get("comparable_signals") or []
    if peers:
        signal = peers[0]
        signal_name = signal.get("price_type", "another market measure").replace("_", " ")
        peer_recent = signal.get("recent_comparison") or {}
        peer_change = peer_recent.get("percentage_change")
        if peer_change is not None:
            return (
                movement + f" The matching {signal_name} price also moved by "
                f"{float(peer_change):+.1f}% over those same dates. "
                "That is a clue, but it does not prove why the shop price changed."
            )
    return (
        movement + " These reports show what changed, but not why. "
        "PRICEPATH needs recent evidence about market supply or demand before it can name a likely reason."
    )


def _response_text(payload: dict[str, Any]) -> str:
    direct = payload.get("output_text")
    if isinstance(direct, str) and direct.strip():
        return direct.strip()
    parts: list[str] = []
    for item in payload.get("output", []):
        if not isinstance(item, dict) or item.get("type") != "message":
            continue
        for content in item.get("content", []):
            if isinstance(content, dict) and content.get("type") == "output_text":
                value = content.get("text")
                if isinstance(value, str) and value.strip():
                    parts.append(value.strip())
    return "\n".join(parts).strip()


def _ask_openai(metrics: dict[str, Any], question: str) -> str:
    instructions = (
        "You are PRICEPATH India's evidence-grounded food-price explainer. "
        "Write for an ordinary shopper, not an economist. Answer in at most 2 short sentences. "
        "Use everyday words and Indian rupees. Prioritise recent_comparison for a current question; use the long-period change only as context. "
        "First say what the supplied records show. Only mention a possible reason when the supplied evidence directly supports it. "
        "Compare a wholesale series only when its recent_comparison has the exact same previous and latest dates as the retail series. "
        "A matching wholesale movement or arrivals change is a clue, not proof of cause. "
        "Ignore wholesale or arrivals observations more than 45 days old as explanations of today's price. "
        "Never invent weather, transport, fuel, demand, stocks, policy or market events. "
        "If the evidence cannot establish why, say plainly that the price change is visible "
        "but the cause cannot yet be confirmed. State when the observation is old. "
        "Do not mention model names, datasets, JSON, or technical jargon."
    )
    response = requests.post(
        f"{settings.openai_base_url}/responses",
        headers={
            "Authorization": f"Bearer {settings.openai_api_key}",
            "Content-Type": "application/json",
        },
        json={
            "model": settings.openai_model,
            "instructions": instructions,
            "input": (
                "Shopper question: " + question + "\n\n"
                "Verified evidence (JSON; use only these facts):\n"
                + json.dumps(metrics, ensure_ascii=False, default=str)
            ),
            "max_output_tokens": 180,
            "store": False,
        },
        timeout=settings.openai_timeout_seconds,
    )
    response.raise_for_status()
    result = _response_text(response.json())
    if not result:
        raise ValueError("OpenAI returned no text.")
    return result


def _ask_ollama(metrics: dict[str, Any], question: str) -> str:
    prompt = (
        "Explain these food price facts to an ordinary shopper in at most two short sentences. "
        "Use only supplied evidence. Do not invent causes or claim causation. If cause is not proven, say so.\n"
        f"Question: {question}\nEvidence: {json.dumps(metrics, ensure_ascii=False, default=str)}"
    )
    response = requests.post(
        f"{settings.ollama_base_url}/api/generate",
        json={"model": settings.ollama_model, "prompt": prompt, "stream": False},
        timeout=settings.ollama_timeout_seconds,
    )
    response.raise_for_status()
    result = str(response.json().get("response", "")).strip()
    if not result:
        raise ValueError("Ollama returned an empty response.")
    return result


def explain_with_ai(metrics: dict[str, Any], question: str | None = None) -> dict[str, Any]:
    """Return a plain-language evidence summary; hosted OpenAI is optional and secret-backed."""
    question = question or f"Why did {metrics.get('commodity', 'this item')} prices change?"
    fallback = deterministic_explanation(metrics)
    if settings.openai_api_key:
        try:
            return {
                "mode": "openai",
                "model": settings.openai_model,
                "explanation": _ask_openai(metrics, question),
            }
        except (requests.RequestException, ValueError, KeyError) as exc:
            logger.warning("OpenAI explanation unavailable; using verified fallback: %s", exc)
            return {
                "mode": "deterministic_fallback",
                "explanation": fallback,
                "fallback_reason": "The AI service could not be reached.",
            }
    if settings.ollama_enabled:
        try:
            return {"mode": "local_ollama", "explanation": _ask_ollama(metrics, question)}
        except (requests.RequestException, ValueError, KeyError) as exc:
            logger.warning("Local AI explanation unavailable; using verified fallback: %s", exc)
    return {
        "mode": "deterministic_fallback",
        "explanation": fallback,
        "fallback_reason": "AI is not connected yet. This is a factual data summary, not a generated AI answer.",
    }
