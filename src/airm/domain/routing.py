from __future__ import annotations

from collections.abc import Mapping
from typing import Literal

from airm.usecases import SystemType


def identify_ai(
    payload: Mapping[str, object],
) -> tuple[Literal["yes", "no", "uncertain"], float, str, bool]:
    system_type = str(payload.get("system_type", "unknown")).lower()
    name = str(payload.get("name", "")).lower()
    purpose = str(payload.get("business_purpose", "")).lower()
    text = f"{name} {purpose}"
    providers = payload.get("third_party_providers", [])

    if system_type == SystemType.RPA.value or ("fixed rule" in text and "robot" in text):
        return "no", 0.95, "Fixed-rule RPA is excluded from AI as a learning-based system.", False
    if system_type in {SystemType.ML.value, SystemType.GENAI.value, SystemType.AGENT.value}:
        embedded = bool(providers) and any(
            marker in text for marker in ("ai", "summar", "copilot", "generative")
        )
        return "yes", 0.95, "The use case invokes an ML, generative AI, or agent system.", embedded
    if "artificial intelligence" in text or "machine learning" in text or "ai " in text:
        return (
            "yes",
            0.80,
            "The description identifies AI or machine learning functionality.",
            bool(providers),
        )
    if system_type == SystemType.UNKNOWN.value:
        return (
            "uncertain",
            0.40,
            "The submitted system type and description do not establish AI status.",
            bool(providers),
        )
    return (
        "uncertain",
        0.50,
        "The available facts are insufficient for a definitive AI identification.",
        bool(providers),
    )


def route_assessment(payload: Mapping[str, object]) -> tuple[Literal["basic", "full"], str]:
    name = str(payload.get("name", "")).lower()
    purpose = str(payload.get("business_purpose", "")).lower()
    system_type = str(payload.get("system_type", "unknown")).lower()
    text = f"{name} {purpose}"
    customer_facing = bool(payload.get("customer_facing", False))
    human_involvement = str(payload.get("human_involvement", "")).lower()

    if system_type in {"ml", "genai", "agent"} and any(
        term in text for term in ("credit", "underwriting", "high-risk", "high risk")
    ):
        return "full", "Potentially material customer or stakeholder impact requires the full path."
    if customer_facing:
        return "full", "Customer-facing use can materially affect customers or stakeholders."
    if any(term in text for term in ("email", "meeting summar", "policy chatbot")):
        if "without" in human_involvement and "review" in human_involvement:
            return (
                "full",
                "Outputs are used without human review, so footnote 13 requires escalation.",
            )
        return "basic", "Illustrative low-impact use with human review follows the basic path."
    return "full", "The potential impact is uncertain, so Guidelines 2.3 requires the full path."
