from __future__ import annotations

from typing import Literal

from airm.domain.rubric import Methodology

Tier = Literal["LOW", "MEDIUM", "HIGH"]
Readiness = Literal["ready", "not_ready", "conditional"]


def lower_tier(tier: Tier) -> Tier:
    if tier == "HIGH":
        return "MEDIUM"
    if tier == "MEDIUM":
        return "LOW"
    return "LOW"


def calculate_residual_and_readiness(
    *,
    inherent_tier: Tier,
    statuses: list[Literal["met", "partial", "missing", "unknown", "unverified"]],
    has_critical_gap: bool,
    methodology: Methodology,
) -> tuple[Tier, Readiness]:
    count = len(statuses)
    if count == 0:
        return inherent_tier, "not_ready"

    met = statuses.count("met")
    partial = statuses.count("partial")
    coverage = (met + 0.5 * partial) / count

    if has_critical_gap:
        return inherent_tier, "not_ready"
    if coverage >= 0.85:
        residual = lower_tier(inherent_tier)
        readiness: Readiness = "ready"
    elif coverage >= 0.5:
        residual = inherent_tier
        readiness = "ready"
    else:
        residual = inherent_tier
        readiness = "not_ready"

    appetite = methodology.risk_appetite.max_residual_for_deployment
    rank = {"LOW": 0, "MEDIUM": 1, "HIGH": 2}
    if readiness != "not_ready" and rank[residual] <= rank[appetite]:
        if "unknown" in statuses or "unverified" in statuses:
            readiness = "conditional"
        return residual, readiness
    if readiness == "not_ready":
        return residual, "not_ready"
    return residual, "not_ready"
