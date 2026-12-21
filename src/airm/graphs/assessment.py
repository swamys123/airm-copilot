from __future__ import annotations

from typing import Any, Literal

from langgraph.graph import END, START, StateGraph
from langgraph.types import Send

from airm.domain.routing import identify_ai, route_assessment
from airm.domain.rubric import calculate_inherent_tier, load_methodology
from airm.graphs.retrieval import retrieve_assessment_references
from airm.graphs.state import (
    AssessmentState,
    BasicChecklistItem,
    DimensionScore,
    IdentificationResult,
    RoutingResult,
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

    graph = StateGraph(AssessmentState)
    graph.add_node("identify", identify_with_optional_gateway)
    graph.add_node("route", route_with_optional_gateway)
    graph.add_node("basic_checklist", basic_checklist_node)
    graph.add_node("score_dimension", score_dimension)  # type: ignore[arg-type]
    graph.add_node("aggregate_inherent", aggregate_inherent)
    graph.add_edge(START, "identify")
    graph.add_edge("identify", "route")
    graph.add_conditional_edges(
        "route",
        route_after_assessment,
        {"basic": "basic_checklist"},
    )
    graph.add_edge("score_dimension", "aggregate_inherent")
    graph.add_edge("basic_checklist", END)
    graph.add_edge("aggregate_inherent", END)
    return graph.compile(checkpointer=checkpointer)
