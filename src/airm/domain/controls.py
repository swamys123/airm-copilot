from __future__ import annotations

from pathlib import Path
from typing import Literal

import yaml
from pydantic import BaseModel, Field

Tier = Literal["LOW", "MEDIUM", "HIGH"]


class ControlDefinition(BaseModel):
    area: str = Field(min_length=1)
    para_refs: list[str] = Field(min_length=1)
    predicates: list[str] = Field(min_length=1)
    minimum_tier: Tier
    critical_gap: Literal["high", "agent_or_high"] | None = None


class ControlsCatalog(BaseModel):
    version: str = Field(min_length=1)
    controls: list[ControlDefinition] = Field(min_length=1)


def load_controls_catalog(path: str | Path | None = None) -> ControlsCatalog:
    catalog_path = (
        Path(path) if path is not None else Path(__file__).with_name("controls_catalog.yaml")
    )
    payload = yaml.safe_load(catalog_path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError("controls catalog must be a mapping")
    return ControlsCatalog.model_validate(payload)


def validate_catalog_against_corpus(
    *,
    catalog: ControlsCatalog,
    available_para_refs: set[str],
) -> None:
    missing = {
        reference
        for control in catalog.controls
        for reference in control.para_refs
        if not reference.startswith("fn:") and reference not in available_para_refs
    }
    if missing:
        raise ValueError(
            "controls catalog contains paragraphs absent from the corpus: "
            + ", ".join(sorted(missing))
        )


def _tier_rank(tier: Tier) -> int:
    return {"LOW": 0, "MEDIUM": 1, "HIGH": 2}[tier]


def select_controls(
    *,
    payload: dict[str, object],
    inherent_tier: Tier,
    reliance_score: int = 1,
    catalog: ControlsCatalog | None = None,
) -> list[ControlDefinition]:
    selected: list[ControlDefinition] = []
    active = catalog or load_controls_catalog()
    system_type = str(payload.get("system_type", "unknown")).lower()
    lifecycle = str(payload.get("lifecycle_status", "proposed")).lower()
    customer_facing = bool(payload.get("customer_facing", False))
    third_party = bool(payload.get("third_party_providers"))
    affects_individuals = bool(
        customer_facing
        and any(
            marker in str(payload).lower()
            for marker in ("credit", "underwriting", "pricing", "advice")
        )
    )
    regulated = bool(
        customer_facing
        and any(
            marker in str(payload).lower() for marker in ("regulated", "credit", "underwriting")
        )
    )

    for control in active.controls:
        if _tier_rank(inherent_tier) < _tier_rank(control.minimum_tier):
            continue
        predicates_matched: list[bool] = []
        for predicate in control.predicates:
            if predicate == "always":
                predicates_matched.append(True)
            elif predicate == "high":
                predicates_matched.append(inherent_tier == "HIGH")
            elif predicate == "uses_data":
                predicates_matched.append(bool(payload.get("data_used")))
            elif predicate in {"customer_facing", "regulated_decision"}:
                predicates_matched.append(customer_facing or regulated)
            elif predicate == "affects_individual_access":
                predicates_matched.append(affects_individuals)
            elif predicate == "reliance":
                predicates_matched.append(reliance_score >= 2)
            elif predicate == "agent":
                predicates_matched.append(system_type == "agent")
            elif predicate == "third_party":
                predicates_matched.append(third_party)
            elif predicate == "model_selection":
                predicates_matched.append(system_type in {"ml", "genai", "agent"})
            elif predicate in {"production", "pilot"}:
                predicates_matched.append(lifecycle in {"production", "pilot"})
            elif predicate == "retired":
                predicates_matched.append(lifecycle in {"retired", "retirement_planned"})
        if any(predicates_matched):
            selected.append(control)
    return selected
