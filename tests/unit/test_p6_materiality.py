from uuid import uuid4

import pytest
from hypothesis import given
from hypothesis import strategies as st
from pydantic import BaseModel

from airm.domain.rubric import (
    calculate_inherent_tier,
    load_methodology,
)
from airm.graphs.assessment import create_assessment_graph
from airm.graphs.state import DimensionScore
from airm.llm.fakes import FakeChatProvider
from airm.llm.gateway import LLMGateway


def test_p6_methodology_is_versioned_and_validated() -> None:
    methodology = load_methodology()
    assert methodology.version == "1.0.0"
    assert set(methodology.weights) == {"impact", "complexity", "reliance"}
    assert set(methodology.anchors) == {"impact", "complexity", "reliance"}


@given(
    impact=st.integers(min_value=1, max_value=4),
    complexity=st.integers(min_value=1, max_value=4),
    reliance=st.integers(min_value=1, max_value=4),
)
def test_p6_inherent_tier_is_monotonic(
    impact: int,
    complexity: int,
    reliance: int,
) -> None:
    rank = {"LOW": 0, "MEDIUM": 1, "HIGH": 2}
    tier = calculate_inherent_tier(impact, complexity, reliance)
    if impact < 4:
        raised = calculate_inherent_tier(impact + 1, complexity, reliance)
        assert rank[raised] >= rank[tier]
    if complexity < 4:
        raised = calculate_inherent_tier(impact, complexity + 1, reliance)
        assert rank[raised] >= rank[tier]
    if reliance < 4:
        raised = calculate_inherent_tier(impact, complexity, reliance + 1)
        assert rank[raised] >= rank[tier]


def test_p6_high_impact_rule_and_branch_order_are_deterministic() -> None:
    methodology = load_methodology()
    assert calculate_inherent_tier(4, 1, 1, methodology) == "HIGH"

    forward = [
        DimensionScore(
            dimension="impact",
            score=4,
            rationale="Directly affects customer access.",
            confidence=0.9,
            citations=["4.12(a)"],
        ),
        DimensionScore(
            dimension="complexity",
            score=2,
            rationale="Standard supervised model.",
            confidence=0.9,
            citations=["4.12(b)"],
        ),
        DimensionScore(
            dimension="reliance",
            score=2,
            rationale="Human reviews each output.",
            confidence=0.9,
            citations=["4.12(c)"],
        ),
    ]
    reversed_scores = list(reversed(forward))
    forward_values = {score.dimension: score.score for score in forward}
    reversed_values = {score.dimension: score.score for score in reversed_scores}
    assert calculate_inherent_tier(
        forward_values["impact"],
        forward_values["complexity"],
        forward_values["reliance"],
    ) == calculate_inherent_tier(
        reversed_values["impact"],
        reversed_values["complexity"],
        reversed_values["reliance"],
    )


@pytest.mark.parametrize(
    ("payload", "expected_tier"),
    [
        (
            {
                "name": "ML retail credit scoring",
                "business_purpose": "Underwrite retail credit decisions",
                "system_type": "ml",
                "customer_facing": True,
                "human_involvement": "A human reviews every decision",
            },
            "HIGH",
        ),
        (
            {
                "name": "Customer-facing GenAI chatbot",
                "business_purpose": "Answer customer product and fee questions",
                "system_type": "genai",
                "customer_facing": True,
                "human_involvement": "Human-on-the-loop sampling reviews outputs",
            },
            "HIGH",
        ),
        (
            {
                "name": "ML AML transaction monitoring",
                "business_purpose": "Monitor transactions for financial crime",
                "system_type": "ml",
                "third_party_providers": ["VendorA"],
                "human_involvement": "A human reviews alerts",
            },
            "HIGH",
        ),
        (
            {
                "name": "AI payment agent",
                "business_purpose": "Initiate payments after drafting instructions",
                "system_type": "agent",
                "customer_facing": True,
                "level_of_autonomy": "autonomous",
                "human_involvement": "The agent acts without human review",
            },
            "HIGH",
        ),
    ],
)
async def test_p6_full_path_has_three_dimension_branches_and_tier(
    payload: dict[str, object],
    expected_tier: str,
) -> None:
    provider = FakeChatProvider()
    gateway: LLMGateway[BaseModel] = LLMGateway(provider)
    graph = create_assessment_graph(gateway=gateway)
    assessment_id = uuid4()
    result = await graph.ainvoke(
        {
            "assessment_id": assessment_id,
            "tenant_id": uuid4(),
            "use_case_id": uuid4(),
            "corpus_id": uuid4(),
            "payload": payload,
            "status": "started",
            "retry_count": 0,
        },
        config={"configurable": {"thread_id": str(assessment_id)}},
    )

    assert result["routing"].path == "full"
    assert {score.dimension for score in result["dimension_scores"]} == {
        "impact",
        "complexity",
        "reliance",
    }
    assert len(result["dimension_scores"]) == 3
    assert result["inherent_tier"] == expected_tier
    assert result["methodology_version"] == "1.0.0"
