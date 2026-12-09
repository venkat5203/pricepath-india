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



def _weekly_fallback_explanation(item: dict[str, Any]) -> str:
    change = item.get("change_pct")
    if change is None:
        return (
            "There is no matching report from about a week earlier, so a seven-day "
            "change cannot be calculated yet."
        )
    pct = float(change)
    direction = "rose" if pct > 0.05 else "fell" if pct < -0.05 else "was almost unchanged"
    peer = item.get("wholesale_comparison")
    if not peer:
        return (
            f"The reported retail price {direction} by {abs(pct):.1f}%. "
            "There is no matching wholesale report for the same dates, so the data "
            "does not confirm what caused the change."
        )
    wholesale_pct = float(peer.get("change_pct") or 0)
    if pct * wholesale_pct > 0:
        wholesale_direction = "also rose" if wholesale_pct > 0 else "also fell"
        return (
            f"The matching wholesale price {wholesale_direction} ({abs(wholesale_pct):.1f}%). "
            "That suggests the movement was visible earlier in the supply chain too, "
            "but it does not prove the exact cause."
        )
    return (
        f"The retail price {direction} by {abs(pct):.1f}%, while the matching wholesale "
        f"price moved the other way ({wholesale_pct:+.1f}%). The available reports do "
        "not show a clear shared upstream reason."
    )


def explain_weekly_moves(items: list[dict[str, Any]]) -> dict[str, Any]:
    """Explain an entire weekly price board in one evidence-grounded AI request."""
    explanations = {
        item["commodity"]: _weekly_fallback_explanation(item)
        for item in items
    }
    comparable = [item for item in items if item.get("change_pct") is not None]
    increased = sum(float(item["change_pct"]) > 0.05 for item in comparable)
    decreased = sum(float(item["change_pct"]) < -0.05 for item in comparable)
    unchanged = len(comparable) - increased - decreased
    period = ""
    if comparable:
        start = min(item["previous_date"] for item in comparable)
        end = max(item["latest_date"] for item in comparable)
        period = f" between {start} and {end}"
    overview = (
        f"Across {len(comparable)} comparable food items{period}, "
        f"{increased} became costlier, {decreased} became cheaper and "
        f"{unchanged} changed very little. The wholesale comparison is a clue "
        "about wider price pressure, not proof of the exact cause."
    )
    if not settings.openai_api_key or not items:
        return {
            "mode": "deterministic_fallback",
            "overview": overview,
            "explanations": explanations,
            "fallback_reason": "OPENAI_API_KEY is not configured on the backend.",
        }

    evidence = []
    for item in items:
        evidence.append({
            "item": item["commodity"],
            "latest_price_inr_per_unit": item["latest_price"],
            "unit": item["base_unit"],
            "previous_price": item["previous_price"],
            "previous_report_date": item["previous_date"],
            "latest_report_date": item["latest_date"],
            "seven_day_change_percent": item["change_pct"],
            "matching_wholesale_change_percent": (
                item.get("wholesale_comparison", {}).get("change_pct")
                if item.get("wholesale_comparison") else None
            ),
        })

    instructions = (
        "You are the weekly food-price analyst for PRICEPATH India. Write for an "
        "ordinary household in clear, natural Indian English. You receive a compact "
        "set of verified government-reported price comparisons. Explain what changed "
        "and what the evidence suggests, without jargon. Return only valid JSON with "
        "this exact shape: {\"overview\": string, \"items\": "
        "[{\"item\": string, \"explanation\": string}]}. Include every item "
        "exactly once. Each explanation must be one or two short sentences. "
        "Use only the supplied facts. When retail and its exact-date wholesale "
        "reference move in the same direction, say the movement is also visible "
        "upstream and may reflect wider price pressure; state that this is not proof. "
        "When they move in opposite directions, say the data does not show a shared "
        "upstream movement. When no wholesale comparison exists, say the reason "
        "cannot be confirmed from these reports. Never invent weather, rainfall, "
        "shortages, transport costs, demand, policy or news events. Do not confuse "
        "a national average with a local shop price. Do not claim that a price was "
        "stable when no previous report exists."
    )
    try:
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
                    "Create this week's market brief using only these verified "
                    "observations:\n" + json.dumps(evidence, ensure_ascii=False)
                ),
                "max_output_tokens": 2600,
                "store": False,
            },
            timeout=settings.openai_timeout_seconds,
        )
        response.raise_for_status()
        raw = _response_text(response.json())
        cleaned = raw.strip()
        if cleaned.startswith("```"):
            cleaned = cleaned.split("\n", 1)[-1].rsplit("```", 1)[0].strip()
        generated = json.loads(cleaned)
        generated_items = generated.get("items", [])
        for result in generated_items:
            name = str(result.get("item", "")).strip()
            explanation = str(result.get("explanation", "")).strip()
            if name in explanations and explanation:
                explanations[name] = explanation
        generated_overview = str(generated.get("overview", "")).strip()
        return {
            "mode": "openai",
            "overview": generated_overview or overview,
            "explanations": explanations,
        }
    except (requests.RequestException, ValueError, KeyError, TypeError) as exc:
        logger.warning("Weekly AI brief unavailable; using verified fallback: %s", exc)
        return {
            "mode": "deterministic_fallback",
            "overview": overview,
            "explanations": explanations,
            "fallback_reason": "The AI service could not be reached; verified price comparisons are still shown.",
        }
