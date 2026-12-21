from __future__ import annotations

from collections.abc import Mapping

GUIDANCE_BY_TOPIC: Mapping[str, tuple[str, ...]] = {
    "identification": ("1.3", "4.2", "4.3", "4.4", "fn:6"),
    "routing": ("2.3", "2.4", "2.5", "fn:13"),
    "basic": ("2.5(a)", "2.5(b)", "2.5(c)", "2.5(d)", "2.5(e)", "2.5(f)"),
    "materiality": ("4.10", "4.11", "4.12", "4.12(a)", "4.12(b)", "4.12(c)", "fn:26"),
}


def retrieve_assessment_references(topic: str) -> tuple[str, ...]:
    return GUIDANCE_BY_TOPIC.get(topic, ())
