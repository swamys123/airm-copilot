from __future__ import annotations

import operator
from typing import Annotated, Literal, NotRequired, TypedDict
from uuid import UUID

from pydantic import BaseModel, Field


class IdentificationResult(BaseModel):
    is_ai: Literal["yes", "no", "uncertain"]
    rationale: str
    confidence: float = Field(ge=0.0, le=1.0)
    citations: list[str]
    third_party_embedded_ai: bool = False


class BasicChecklistItem(BaseModel):
    para_ref: str
    title: str
    status: Literal["not_started", "in_progress", "satisfied", "gap"]


class RoutingResult(BaseModel):
    path: Literal["basic", "full"]
    rationale: str
    citations: list[str]


class DimensionScore(BaseModel):
    dimension: Literal["impact", "complexity", "reliance"]
    score: int = Field(ge=1, le=4)
    rationale: str
    confidence: float = Field(ge=0.0, le=1.0)
    citations: list[str] = Field(min_length=1)


class ControlExpectation(BaseModel):
    area: str
    para_refs: list[str]
    expectation: str
    checklist: list[str] = Field(default_factory=list)


class GapFinding(BaseModel):
    control_area: str
    status: Literal["met", "partial", "missing", "unknown", "unverified"]
    quote: str | None = None
    chunk_id: str | None = None
    critical: bool = False


class VerificationResult(BaseModel):
    item_id: str
    failed_citations: list[str] = Field(default_factory=list)
    failed_quotes: list[str] = Field(default_factory=list)
    unverified: bool = False


class ReviewPacket(BaseModel):
    assessment_id: UUID
    use_case_id: UUID
    tenant_id: UUID
    identification: IdentificationResult | None = None
    routing: RoutingResult | None = None
    dimension_scores: list[DimensionScore] = Field(default_factory=list)
    inherent_tier: Literal["LOW", "MEDIUM", "HIGH"] | None = None
    residual_tier: Literal["LOW", "MEDIUM", "HIGH"] | None = None
    deployment_readiness: Literal["ready", "not_ready", "conditional"] | None = None
    controls: list[ControlExpectation] = Field(default_factory=list)
    gap_findings: list[GapFinding] = Field(default_factory=list)
    unverified_items: list[VerificationResult] = Field(default_factory=list)
    methodology_version: str | None = None
    corpus_id: UUID


class ReviewDecision(BaseModel):
    decision: Literal["approve", "override", "request_info", "reject"]
    reviewer_subject: str
    reason: str | None = None
    new_tier: Literal["LOW", "MEDIUM", "HIGH"] | None = None


class DimensionBranchInput(TypedDict):
    dimension: Literal["impact", "complexity", "reliance"]
    payload: dict[str, object]
    tenant_id: UUID
    assessment_id: UUID


class AssessmentState(TypedDict):
    assessment_id: UUID
    tenant_id: UUID
    use_case_id: UUID
    corpus_id: UUID
    payload: dict[str, object]
    identification: NotRequired[IdentificationResult]
    routing: NotRequired[RoutingResult]
    basic_checklist: NotRequired[list[BasicChecklistItem]]
    dimension_scores: NotRequired[Annotated[list[DimensionScore], operator.add]]
    inherent_tier: NotRequired[Literal["LOW", "MEDIUM", "HIGH"]]
    methodology_version: NotRequired[str]
    dependency_flags: NotRequired[list[str]]
    controls: NotRequired[Annotated[list[ControlExpectation], operator.add]]
    gap_findings: NotRequired[Annotated[list[GapFinding], operator.add]]
    residual_tier: NotRequired[Literal["LOW", "MEDIUM", "HIGH"]]
    deployment_readiness: NotRequired[Literal["ready", "not_ready", "conditional"]]
    verification_failures: NotRequired[list[VerificationResult]]
    review_task_id: NotRequired[UUID]
    review_packet: NotRequired[ReviewPacket]
    review_decision: NotRequired[ReviewDecision]
    inventory_id: NotRequired[UUID]
    status: Literal["started", "running", "pending_review", "completed", "failed"]
    retry_count: Annotated[int, "bounded retry counter"]
    error: NotRequired[str]
    dimension: NotRequired[Literal["impact", "complexity", "reliance"]]
    area: NotRequired[str]
    para_refs: NotRequired[list[str]]
