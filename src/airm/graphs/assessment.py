from __future__ import annotations

from typing import Any

from langgraph.graph import END, START, StateGraph

from airm.domain.routing import identify_ai, route_assessment
from airm.graphs.state import (
    AssessmentState,
    BasicChecklistItem,
    IdentificationResult,
    RoutingResult,
)


async def identify_node(state: AssessmentState) -> dict[str, object]:
    is_ai, confidence, rationale, third_party = identify_ai(state["payload"])
    citations = ["1.3"]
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


def create_assessment_graph(checkpointer: Any | None = None) -> Any:
    graph = StateGraph(AssessmentState)
    graph.add_node("identify", identify_node)
    graph.add_node("route", route_node)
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
