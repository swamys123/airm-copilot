from __future__ import annotations

from pathlib import Path
from uuid import uuid4

import yaml
from fastapi.testclient import TestClient
from pydantic import BaseModel, SecretStr

from airm.api.main import create_app
from airm.core.config import Settings
from airm.core.security import create_dev_token
from airm.domain.routing import identify_ai, route_assessment
from airm.graphs.assessment import create_assessment_graph
from airm.graphs.retrieval import retrieve_assessment_references
from airm.llm.fakes import FakeChatProvider
from airm.llm.gateway import LLMGateway
from airm.llm.prompts import load_prompt


def test_fixed_rule_rpa_is_not_ai() -> None:
    is_ai, confidence, _rationale, _third_party = identify_ai(
        {
            "name": "Fixed-rule RPA",
            "business_purpose": "Process invoices with fixed robot rules",
            "system_type": "rpa",
        }
    )
    assert is_ai == "no"
    assert confidence >= 0.9


def test_third_party_embedded_ai_is_identified() -> None:
    is_ai, _confidence, _rationale, third_party = identify_ai(
        {
            "name": "CRM SaaS",
            "business_purpose": "CRM with AI summarisation",
            "system_type": "genai",
            "third_party_providers": ["VendorA"],
        }
    )
    assert is_ai == "yes"
    assert third_party is True


def test_basic_examples_and_full_unknown_route() -> None:
    assert (
        route_assessment(
            {
                "name": "Meeting summariser",
                "business_purpose": "Summarise internal meetings",
                "system_type": "genai",
                "human_involvement": "A human reviews outputs before use",
            }
        )[0]
        == "basic"
    )
    assert (
        route_assessment(
            {
                "name": "Credit scoring",
                "business_purpose": "Underwriting decision",
                "system_type": "ml",
                "customer_facing": True,
            }
        )[0]
        == "full"
    )


def test_p5_prompts_and_reference_retrieval_are_versioned() -> None:
    identify_prompt = load_prompt("identify_ai")
    applicability_prompt = load_prompt("applicability")
    checklist_prompt = load_prompt("basic_checklist")

    assert "Never invent paragraph numbers" in identify_prompt
    assert "When uncertain, choose `full`" in applicability_prompt
    assert "2.5(a)-(f)" in checklist_prompt
    assert retrieve_assessment_references("identification")[:3] == ("1.3", "4.2", "4.3")


def test_p5_golden_cases_identification_and_routing() -> None:
    golden_path = Path("eval/golden/use_cases.yaml")
    cases = yaml.safe_load(golden_path.read_text(encoding="utf-8"))
    assert isinstance(cases, list)
    for case in cases:
        payload = dict(case)
        is_ai, _confidence, _rationale, _third_party = identify_ai(payload)
        path, _rationale = route_assessment(payload)
        expected_path = "not_ai" if case["expected_is_ai"] == "no" else case["expected_path"]
        actual_path = "not_ai" if is_ai == "no" else path
        assert is_ai == case["expected_is_ai"]
        assert actual_path == expected_path


def test_p5_assessment_start_status_and_tenant_isolation() -> None:
    tenant_id = uuid4()
    other_tenant_id = uuid4()
    settings = Settings(
        environment="test",
        jwt_secret=SecretStr("test-secret-key-at-least-32-characters"),
        _env_file=None,
    )
    app = create_app(settings)
    token = create_dev_token(
        subject="submitter@example.com",
        tenant_id=tenant_id,
        roles=["submitter"],
        secret="test-secret-key-at-least-32-characters",
    )
    other_token = create_dev_token(
        subject="other@example.com",
        tenant_id=other_tenant_id,
        roles=["submitter"],
        secret="test-secret-key-at-least-32-characters",
    )
    payload = {
        "name": "Meeting summariser",
        "business_purpose": "Summarise internal meetings",
        "business_unit": "Operations",
        "owner": "Owner",
        "jurisdictions": ["SG"],
        "system_type": "genai",
        "data_used": "Internal meeting notes",
        "data_classification": "internal",
        "customer_facing": False,
        "level_of_autonomy": "assistive",
        "human_involvement": "A human reviews outputs before use",
    }

    with TestClient(app) as client:
        response = client.post(
            f"/use-cases/{uuid4()}/assessments",
            headers={"Authorization": f"Bearer {token}"},
            json={"payload": payload},
        )
        assert response.status_code == 200
        assessment_id = response.json()["assessment_id"]
        status_response = client.get(
            f"/assessments/{assessment_id}",
            headers={"Authorization": f"Bearer {token}"},
        )
        assert status_response.status_code == 200
        cross_tenant = client.get(
            f"/assessments/{assessment_id}",
            headers={"Authorization": f"Bearer {other_token}"},
        )
        assert cross_tenant.status_code == 404


async def test_p5_graph_uses_gateway_and_filters_hallucinated_citations() -> None:
    provider = FakeChatProvider(
        fixtures={
            "is_ai": "yes",
            "rationale": "The use case invokes an AI system.",
            "confidence": 0.95,
            "citations": ["9.99"],
            "third_party_embedded_ai": False,
            "path": "basic",
        }
    )
    gateway: LLMGateway[BaseModel] = LLMGateway(provider)
    graph = create_assessment_graph(gateway=gateway)
    assessment_id = uuid4()
    tenant_id = uuid4()
    result = await graph.ainvoke(
        {
            "assessment_id": assessment_id,
            "tenant_id": tenant_id,
            "use_case_id": uuid4(),
            "corpus_id": uuid4(),
            "payload": {
                "name": "Meeting summariser",
                "business_purpose": "Summarise internal meetings",
                "system_type": "genai",
                "human_involvement": "A human reviews outputs before use",
            },
            "status": "started",
            "retry_count": 0,
        },
        config={"configurable": {"thread_id": str(assessment_id)}},
    )

    assert result["identification"].is_ai == "yes"
    assert result["identification"].citations == ["1.3"]
