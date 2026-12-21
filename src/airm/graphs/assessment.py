from __future__ import annotations

import hashlib
from typing import Any, Literal
from uuid import uuid4

from langgraph.graph import END, START, StateGraph
from langgraph.types import Send, interrupt

from airm.domain.controls import load_controls_catalog, select_controls
from airm.domain.residual import calculate_residual_and_readiness
from airm.domain.routing import identify_ai, route_assessment
from airm.domain.rubric import calculate_inherent_tier, load_methodology
from airm.graphs.retrieval import retrieve_assessment_references
from airm.graphs.state import (
    AssessmentState,
    BasicChecklistItem,
    ControlExpectation,
    DimensionScore,
    GapFinding,
    IdentificationResult,
    ReviewDecision,
    ReviewPacket,
    RoutingResult,
    VerificationResult,
)
from airm.llm.prompts import load_prompt


async def identify_node(state: AssessmentState) -> dict[str, object]:
    references = retrieve_assessment_references("identification")
    is_ai, confidence, rationale, third_party = identify_ai(state["payload"])
    citations = [reference for reference in references if not reference.startswith("fn:")]
    if "1.3" not in citations:
        citations.insert(0, "1.3")
    if third_party:
        citations.append("4.2")
    return {
        "identification": IdentificationResult(
            is_ai=is_ai,
            rationale=rationale,
            confidence=confidence,
            citations=citations,
            third_party_embedded_ai=third_party,
        ),
        "status": "running",
    }


async def route_node(state: AssessmentState) -> dict[str, object]:
    identification = state.get("identification")
    if identification is not None and identification.is_ai == "no":
        return {
            "routing": RoutingResult(
                path="basic",
                rationale="Non-AI use case does not enter the full assessment path.",
                citations=["2.3"],
            ),
            "status": "completed",
        }
    if identification is not None and (
        identification.is_ai == "uncertain" or identification.confidence < 0.7
    ):
        return {
            "routing": RoutingResult(
                path="full",
                rationale=(
                    "Low-confidence or uncertain identification is escalated to human review."
                ),
                citations=["4.3"],
            ),
            "status": "pending_review",
        }
    path, rationale = route_assessment(state["payload"])
    return {
        "routing": RoutingResult(
            path=path,
            rationale=rationale,
            citations=["2.3", "2.4"],
        ),
        "status": "pending_review" if path == "full" else "running",
    }


async def basic_checklist_node(state: AssessmentState) -> dict[str, object]:
    items = [
        BasicChecklistItem(para_ref=f"2.5({letter})", title=title, status="not_started")
        for letter, title in (
            ("a", "Accountability"),
            ("b", "Permitted use and human oversight"),
            ("c", "Approved tool list"),
            ("d", "Staff education"),
            ("e", "Compliance checks"),
            ("f", "Periodic review"),
        )
    ]
    return {"basic_checklist": items, "status": "completed"}


def route_after_assessment(state: AssessmentState) -> str | list[Send]:
    routing = state.get("routing")
    if routing is not None and routing.path == "basic":
        return "basic"
    return fan_out_dimensions(state)


def fan_out_dimensions(state: AssessmentState) -> list[Send]:
    return [
        Send(
            "score_dimension",
            {
                "dimension": dimension,
                "payload": state["payload"],
                "tenant_id": state["tenant_id"],
                "assessment_id": state["assessment_id"],
                "use_case_id": state["use_case_id"],
                "corpus_id": state["corpus_id"],
                "status": state["status"],
                "retry_count": state["retry_count"],
            },
        )
        for dimension in ("impact", "complexity", "reliance")
    ]


def _fallback_dimension_score(
    dimension: Literal["impact", "complexity", "reliance"],
    payload: dict[str, object],
) -> DimensionScore:
    text = " ".join(
        str(payload.get(key, "")).lower()
        for key in ("name", "business_purpose", "human_involvement", "level_of_autonomy")
    )
    system_type = str(payload.get("system_type", "unknown")).lower()
    customer_facing = bool(payload.get("customer_facing", False))

    if dimension == "impact":
        if any(
            marker in text
            for marker in (
                "credit",
                "underwriting",
                "pricing",
                "financial crime",
                "regulated decision",
                "payment",
            )
        ):
            score = 4
        elif customer_facing or any(
            marker in text for marker in ("personal data", "confidential", "customer outcome")
        ):
            score = 3
        elif "internal" in text:
            score = 2
        else:
            score = 1
        citation = "4.12(a)"
    elif dimension == "complexity":
        if system_type in {"agent"} or "agent" in text:
            score = 4
        elif system_type in {"genai", "ml"} or "third-party" in text:
            score = 3
        elif system_type == "rpa":
            score = 1
        else:
            score = 2
        citation = "4.12(b)"
    else:
        if "fully automated" in text or "without human" in text or "agent" in text:
            score = 4
        elif "sampling" in text or "human-on-the-loop" in text:
            score = 3
        elif "human" in text or "review" in text:
            score = 2
        else:
            score = 1
        citation = "4.12(c)"

    return DimensionScore(
        dimension=dimension,
        score=score,
        rationale=f"Deterministic {dimension} scoring based on submitted use-case facts.",
        confidence=0.75,
        citations=[citation],
    )


def aggregate_inherent(state: AssessmentState) -> dict[str, object]:
    methodology = load_methodology()
    scores = state.get("dimension_scores", [])
    by_dimension = {score.dimension: score for score in scores}
    required = {"impact", "complexity", "reliance"}
    if set(by_dimension) != required or len(scores) != 3:
        raise ValueError("materiality aggregation requires exactly three dimension scores")

    tier = calculate_inherent_tier(
        impact=by_dimension["impact"].score,
        complexity=by_dimension["complexity"].score,
        reliance=by_dimension["reliance"].score,
        methodology=methodology,
    )
    dependencies = state["payload"].get("dependencies", [])
    dependency_flags: list[str] = []
    if isinstance(dependencies, list):
        for dependency in dependencies:
            if isinstance(dependency, dict):
                tier_hint = str(dependency.get("tier", "")).upper()
                name = str(dependency.get("name") or dependency.get("ref") or "unknown")
                if tier_hint == "HIGH":
                    dependency_flags.append(
                        f"Dependency on HIGH use case: {name}. Review required; tier unchanged."
                    )

    return {
        "inherent_tier": tier,
        "methodology_version": methodology.version,
        "dependency_flags": dependency_flags,
        "status": "pending_review",
    }


def _reliance_score(state: AssessmentState) -> int:
    for score in state.get("dimension_scores", []):
        if score.dimension == "reliance":
            return score.score
    return 1


def fan_out_controls(state: AssessmentState) -> list[Send]:
    inherent = state.get("inherent_tier")
    if inherent is None:
        return []
    catalog = load_controls_catalog()
    reliance = _reliance_score(state)
    controls = select_controls(
        payload=state["payload"],
        inherent_tier=inherent,
        reliance_score=reliance,
        catalog=catalog,
    )
    return [
        Send(
            "tailor_control",
            {
                "area": control.area,
                "para_refs": control.para_refs,
                "payload": state["payload"],
                "tenant_id": state["tenant_id"],
                "assessment_id": state["assessment_id"],
                "corpus_id": state["corpus_id"],
                "status": state["status"],
                "retry_count": state["retry_count"],
            },
        )
        for control in controls
    ]


def _evidence_for_control(
    payload: dict[str, object],
    area: str,
) -> list[dict[str, object]]:
    raw = payload.get("evidence")
    if not isinstance(raw, list):
        return []
    matches: list[dict[str, object]] = []
    for item in raw:
        if not isinstance(item, dict):
            continue
        item_area = str(item.get("control_area") or item.get("area") or "")
        if item_area in {"", area}:
            matches.append(item)
    return matches


def _gap_for_control(
    *,
    area: str,
    payload: dict[str, object],
    critical: bool,
) -> GapFinding:
    evidence = _evidence_for_control(payload, area)
    for item in evidence:
        quote = str(item.get("quote") or "").strip()
        chunk_id = str(item.get("chunk_id") or "").strip()
        if quote and chunk_id and len(quote.split()) <= 25:
            status = str(item.get("status") or "met").lower()
            if status == "met":
                return GapFinding(
                    control_area=area,
                    status="met",
                    quote=quote,
                    chunk_id=chunk_id,
                    critical=critical,
                )
            if status == "partial":
                return GapFinding(
                    control_area=area,
                    status="partial",
                    quote=quote,
                    chunk_id=chunk_id,
                    critical=critical,
                )
    if evidence:
        return GapFinding(
            control_area=area,
            status="unknown",
            critical=critical,
        )
    return GapFinding(
        control_area=area,
        status="missing",
        critical=critical,
    )


def aggregate_residual(state: AssessmentState) -> dict[str, object]:
    inherent = state.get("inherent_tier")
    if inherent is None:
        raise ValueError("residual analysis requires an inherent tier")
    findings = state.get("gap_findings", [])
    statuses = [finding.status for finding in findings]
    has_critical_gap = any(finding.critical for finding in findings)
    methodology = load_methodology()
    residual, readiness = calculate_residual_and_readiness(
        inherent_tier=inherent,
        statuses=statuses,
        has_critical_gap=has_critical_gap,
        methodology=methodology,
    )
    return {
        "residual_tier": residual,
        "deployment_readiness": readiness,
        "status": "pending_review",
    }


def verify_citations(state: AssessmentState) -> dict[str, object]:
    catalog = load_controls_catalog()
    allowed = {para_ref for control in catalog.controls for para_ref in control.para_refs}
    allowed.update(
        {
            "1.3",
            "2.3",
            "2.4",
            "2.5",
            "4.10",
            "4.11",
            "4.12",
            "4.12(a)",
            "4.12(b)",
            "4.12(c)",
        }
    )

    failures: list[VerificationResult] = []
    findings = state.get("gap_findings", [])
    evidence_payload = state["payload"].get("evidence")
    evidence_items = evidence_payload if isinstance(evidence_payload, list) else []
    evidence_by_chunk = {
        str(item.get("chunk_id")): str(item.get("quote") or "")
        for item in evidence_items
        if isinstance(item, dict)
    }

    for control in state.get("controls", []):
        bad_citations = [ref for ref in control.para_refs if ref not in allowed]
        bad_quotes: list[str] = []
        for finding in findings:
            if finding.control_area != control.area:
                continue
            if finding.status == "met" and (
                finding.chunk_id is None
                or finding.quote is None
                or evidence_by_chunk.get(finding.chunk_id) != finding.quote
            ):
                bad_quotes.append(finding.quote or "")
        if bad_citations or bad_quotes:
            failures.append(
                VerificationResult(
                    item_id=control.area,
                    failed_citations=bad_citations,
                    failed_quotes=bad_quotes,
                    unverified=True,
                )
            )

    if not failures:
        return {"verification_failures": [], "status": "pending_review"}
    retry_count = state["retry_count"]
    if retry_count >= 2:
        return {
            "verification_failures": failures,
            "retry_count": retry_count,
            "status": "pending_review",
        }
    return {
        "verification_failures": failures,
        "retry_count": retry_count + 1,
        "status": "pending_review",
    }


def retry_citations(state: AssessmentState) -> dict[str, object]:
    failed_ids = {failure.item_id for failure in state.get("verification_failures", [])}
    for finding in state.get("gap_findings", []):
        if finding.control_area in failed_ids:
            finding.status = "unverified"
            finding.quote = None
            finding.chunk_id = None
    catalog = load_controls_catalog()
    retained = [control for control in state.get("controls", []) if control.area in failed_ids]
    allowed = {ref for control in catalog.controls for ref in control.para_refs}
    for control in retained:
        control.para_refs = [para_ref for para_ref in control.para_refs if para_ref in allowed]
    return {"verification_failures": []}


def route_after_verification(state: AssessmentState) -> str:
    failures = state.get("verification_failures", [])
    if failures and state["retry_count"] <= 1:
        return "retry"
    return route_after_assessment_completion(state)


def _basic_path_should_sample(state: AssessmentState) -> bool:
    routing = state.get("routing")
    if routing is None or routing.path != "basic":
        return False
    digest = hashlib.sha256(str(state["assessment_id"]).encode("ascii")).digest()
    value = int.from_bytes(digest[:8], "big") / (2**64)
    return value < 0.2


def route_after_assessment_completion(state: AssessmentState) -> str:
    routing = state.get("routing")
    if routing is not None and routing.path == "full":
        return "open_review"
    if _basic_path_should_sample(state):
        return "open_review"
    if state.get("identification") is not None:
        identification = state["identification"]
        if identification.is_ai == "uncertain" or identification.confidence < 0.7:
            return "open_review"
    return "complete"


def open_review_task(state: AssessmentState) -> dict[str, object]:
    review_task_id = state.get("review_task_id") or uuid4()
    packet = ReviewPacket(
        assessment_id=state["assessment_id"],
        use_case_id=state["use_case_id"],
        tenant_id=state["tenant_id"],
        identification=state.get("identification"),
        routing=state.get("routing"),
        dimension_scores=list(state.get("dimension_scores", [])),
        inherent_tier=state.get("inherent_tier"),
        residual_tier=state.get("residual_tier"),
        deployment_readiness=state.get("deployment_readiness"),
        controls=list(state.get("controls", [])),
        gap_findings=list(state.get("gap_findings", [])),
        unverified_items=list(state.get("verification_failures", [])),
        methodology_version=state.get("methodology_version"),
        corpus_id=state["corpus_id"],
    )
    return {
        "review_task_id": review_task_id,
        "review_packet": packet,
        "status": "pending_review",
    }


def human_review(state: AssessmentState) -> dict[str, object]:
    packet = state["review_packet"]
    decision = interrupt(packet.model_dump(mode="json"))
    if not isinstance(decision, dict):
        raise ValueError("Human review resume payload must be an object")
    parsed = ReviewDecision.model_validate(decision)
    if parsed.decision == "override" and (
        parsed.reason is None or not parsed.reason.strip() or parsed.new_tier is None
    ):
        raise ValueError("Override requires a reason and a new tier")
    if (
        parsed.decision == "approve"
        and state.get("payload", {}).get("owner") == parsed.reviewer_subject
    ):
        raise ValueError("A reviewer cannot approve their own use case")
    return {"review_decision": parsed, "status": "pending_review"}


def route_after_human_review(state: AssessmentState) -> str:
    decision = state.get("review_decision")
    if decision is None:
        return "complete"
    if decision.decision == "approve" or (
        decision.decision == "override" and decision.new_tier is not None
    ):
        return "finalize"
    return "complete"


def finalize_inventory_record(state: AssessmentState) -> dict[str, object]:
    inventory_id = state.get("inventory_id") or uuid4()
    return {
        "inventory_id": inventory_id,
        "status": "completed",
    }


def create_assessment_graph(checkpointer: Any | None = None, gateway: Any | None = None) -> Any:
    async def identify_with_optional_gateway(state: AssessmentState) -> dict[str, object]:
        if gateway is not None:
            references = retrieve_assessment_references("identification")
            prompt = (
                load_prompt("identify_ai")
                + "\n\nUse case facts:\n"
                + str(state["payload"])
                + "\n\nRetrieved guidance references:\n"
                + ", ".join(references)
            )
            try:
                identification = await gateway.invoke(
                    prompt,
                    IdentificationResult,
                    tenant_id=state["tenant_id"],
                    assessment_id=state["assessment_id"],
                    node="identify_ai",
                    prompt_name="identify_ai",
                    prompt_version="v1",
                )
                (
                    deterministic_is_ai,
                    deterministic_confidence,
                    deterministic_rationale,
                    deterministic_third_party,
                ) = identify_ai(state["payload"])
                if deterministic_is_ai in {"yes", "no"}:
                    identification.is_ai = deterministic_is_ai
                    identification.confidence = deterministic_confidence
                    identification.rationale = deterministic_rationale
                    identification.third_party_embedded_ai = deterministic_third_party
                allowed = set(references)
                identification.citations = [
                    citation for citation in identification.citations if citation in allowed
                ]
                if not identification.citations:
                    identification.citations = ["1.3"]
                return {"identification": identification, "status": "running"}
            except RuntimeError:
                pass
        return await identify_node(state)

    async def route_with_optional_gateway(state: AssessmentState) -> dict[str, object]:
        if gateway is not None:
            references = retrieve_assessment_references("routing")
            prompt = (
                load_prompt("applicability")
                + "\n\nUse case facts:\n"
                + str(state["payload"])
                + "\n\nRetrieved guidance references:\n"
                + ", ".join(references)
            )
            try:
                routing = await gateway.invoke(
                    prompt,
                    RoutingResult,
                    tenant_id=state["tenant_id"],
                    assessment_id=state["assessment_id"],
                    node="route_applicability",
                    prompt_name="applicability",
                    prompt_version="v1",
                )
                identification = state.get("identification")
                if identification is not None and identification.is_ai == "no":
                    deterministic_path = "basic"
                    deterministic_rationale = (
                        "Non-AI use case does not enter the full assessment path."
                    )
                else:
                    deterministic_path, deterministic_rationale = route_assessment(state["payload"])
                routing.path = deterministic_path
                routing.rationale = deterministic_rationale
                allowed = set(references)
                routing.citations = [
                    citation for citation in routing.citations if citation in allowed
                ]
                if not routing.citations:
                    routing.citations = ["2.3"]
                return {
                    "routing": routing,
                    "status": "pending_review" if routing.path == "full" else "running",
                }
            except RuntimeError:
                pass
        return await route_node(state)

    async def score_dimension(branch: AssessmentState) -> dict[str, object]:
        dimension = branch.get("dimension", "impact")
        payload = branch["payload"]
        fallback = _fallback_dimension_score(dimension, payload)
        if gateway is not None:
            references = retrieve_assessment_references("materiality")
            paragraph_ref = {
                "impact": "4.12(a)",
                "complexity": "4.12(b)",
                "reliance": "4.12(c)",
            }[dimension]
            prompt = (
                load_prompt("score_dimension")
                + f"\n\nDimension: {dimension}\n"
                + f"Anchor reference: {paragraph_ref}\n"
                + "\nUse case facts:\n"
                + str(payload)
                + "\n\nRetrieved guidance references:\n"
                + ", ".join(references)
            )
            try:
                score = await gateway.invoke(
                    prompt,
                    DimensionScore,
                    tenant_id=branch["tenant_id"],
                    assessment_id=branch["assessment_id"],
                    node=f"score_{dimension}",
                    prompt_name="score_dimension",
                    prompt_version="v1",
                )
                allowed = set(references)
                score.dimension = dimension
                score.citations = [citation for citation in score.citations if citation in allowed]
                if not score.citations:
                    score.citations = [paragraph_ref]
                return {"dimension_scores": [score]}
            except RuntimeError:
                pass
        return {"dimension_scores": [fallback]}

    async def tailor_control(branch: AssessmentState) -> dict[str, object]:
        area = str(branch["area"])
        para_refs = list(branch.get("para_refs", []))
        payload = branch["payload"]
        inherent = branch.get("inherent_tier")
        system_type = str(payload.get("system_type", "unknown")).lower()
        critical = (
            (area == "contingency_plans" and inherent == "HIGH")
            or (area == "pre_deployment_review" and inherent == "HIGH")
            or (area == "human_oversight" and (system_type == "agent" or inherent == "HIGH"))
        )

        expectation = (
            f"Apply the {area.replace('_', ' ')} control to this use case "
            f"and document a traceable implementation checklist."
        )
        if gateway is not None:
            prompt = (
                load_prompt("tailor_control")
                + f"\n\nControl area: {area}\n"
                + f"Cited references: {', '.join(para_refs)}\n"
                + "\nUse case facts:\n"
                + str(payload)
            )
            try:
                tailored = await gateway.invoke(
                    prompt,
                    ControlExpectation,
                    tenant_id=branch["tenant_id"],
                    assessment_id=branch["assessment_id"],
                    node="tailor_control",
                    prompt_name="tailor_control",
                    prompt_version="v1",
                )
                tailored.area = area
                if not tailored.para_refs:
                    tailored.para_refs = para_refs
                if area == "pre_deployment_review" and inherent != "HIGH":
                    tailored.para_refs = [
                        reference for reference in tailored.para_refs if reference != "5.19"
                    ]
                if not tailored.expectation:
                    tailored.expectation = expectation
                return {
                    "controls": [tailored],
                    "gap_findings": [
                        _gap_for_control(
                            area=area,
                            payload=payload,
                            critical=critical,
                        )
                    ],
                }
            except RuntimeError:
                pass

        tailored = ControlExpectation(
            area=area,
            para_refs=para_refs,
            expectation=expectation,
            checklist=[f"Document evidence for {reference}" for reference in para_refs],
        )
        return {
            "controls": [tailored],
            "gap_findings": [
                _gap_for_control(
                    area=area,
                    payload=payload,
                    critical=critical,
                )
            ],
        }

    graph = StateGraph(AssessmentState)
    graph.add_node("identify", identify_with_optional_gateway)
    graph.add_node("route", route_with_optional_gateway)
    graph.add_node("basic_checklist", basic_checklist_node)
    graph.add_node("score_dimension", score_dimension)  # type: ignore[arg-type]
    graph.add_node("aggregate_inherent", aggregate_inherent)
    graph.add_node("tailor_control", tailor_control)  # type: ignore[arg-type]
    graph.add_node("aggregate_controls", lambda state: {"status": "running"})
    graph.add_node("aggregate_residual", aggregate_residual)
    graph.add_node("verify_citations", verify_citations)
    graph.add_node("retry_citations", retry_citations)
    graph.add_node("open_review_task", open_review_task)
    graph.add_node("human_review", human_review)
    graph.add_node("finalize_inventory_record", finalize_inventory_record)
    graph.add_edge(START, "identify")
    graph.add_edge("identify", "route")
    graph.add_conditional_edges(
        "route",
        route_after_assessment,
        {"basic": "basic_checklist"},
    )
    graph.add_edge("score_dimension", "aggregate_inherent")
    graph.add_conditional_edges(
        "aggregate_inherent",
        fan_out_controls,
    )
    graph.add_edge("tailor_control", "aggregate_controls")
    graph.add_edge("aggregate_controls", "aggregate_residual")
    graph.add_edge("aggregate_residual", "verify_citations")
    graph.add_conditional_edges(
        "verify_citations",
        route_after_verification,
        {"retry": "retry_citations", "open_review": "open_review_task", "complete": END},
    )
    graph.add_edge("retry_citations", "verify_citations")
    graph.add_conditional_edges(
        "basic_checklist",
        route_after_assessment_completion,
        {"open_review": "open_review_task", "complete": END},
    )
    graph.add_edge("open_review_task", "human_review")
    graph.add_conditional_edges(
        "human_review",
        route_after_human_review,
        {"finalize": "finalize_inventory_record", "complete": END},
    )
    graph.add_edge("finalize_inventory_record", END)
    return graph.compile(checkpointer=checkpointer)
