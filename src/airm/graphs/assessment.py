from __future__ import annotations

from typing import Any

from langgraph.graph import END, START, StateGraph

from airm.domain.routing import identify_ai, route_assessment
from airm.graphs.retrieval import retrieve_assessment_references
from airm.graphs.state import (
    AssessmentState,
    BasicChecklistItem,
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


def route_after_assessment(state: AssessmentState) -> str:
    routing = state.get("routing")
    if routing is not None and routing.path == "basic":
        return "basic"
    return "end"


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

    graph = StateGraph(AssessmentState)
    graph.add_node("identify", identify_with_optional_gateway)
    graph.add_node("route", route_with_optional_gateway)
    graph.add_node("basic_checklist", basic_checklist_node)
    graph.add_edge(START, "identify")
    graph.add_edge("identify", "route")
    graph.add_conditional_edges(
        "route",
        route_after_assessment,
        {"basic": "basic_checklist", "end": END},
    )
    graph.add_edge("basic_checklist", END)
    return graph.compile(checkpointer=checkpointer)
