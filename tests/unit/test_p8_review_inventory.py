from __future__ import annotations

import time
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.types import Command
from pydantic import BaseModel, SecretStr, ValidationError

from airm.api.main import ReviewDecisionRequest, create_app
from airm.core.config import Settings
from airm.core.security import create_dev_token
from airm.graphs.assessment import create_assessment_graph
from airm.llm.fakes import FakeChatProvider
from airm.llm.gateway import LLMGateway


@asynccontextmanager
async def _fake_postgres_checkpointer(
    _checkpoint_db_url: str,
) -> AsyncIterator[InMemorySaver]:
    yield InMemorySaver()


def _settings() -> Settings:
    return Settings(
        environment="dev",
        jwt_secret=SecretStr("test-secret-key-at-least-32-characters"),
        _env_file=None,
    )


def _token(*, subject: str, tenant_id: object, roles: list[str]) -> str:
    secret = "test-secret-key-at-least-32-characters"
    return create_dev_token(
        subject=subject,
        tenant_id=tenant_id,  # type: ignore[arg-type]
        roles=roles,  # type: ignore[arg-type]
        secret=secret,
    )


def test_fr_hitl_03_decision_reason_requirements() -> None:
    with pytest.raises(ValidationError):
        ReviewDecisionRequest(decision="reject")
    with pytest.raises(ValidationError):
        ReviewDecisionRequest(decision="request_info")

    assert ReviewDecisionRequest(decision="approve").reason is None
    assert (
        ReviewDecisionRequest(
            decision="reject",
            reason="Required supporting information is missing",
        ).reason
        == "Required supporting information is missing"
    )


def test_fr_hitl_04_review_decision_inventory_report_and_tenant_isolation(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    tenant_id = uuid4()
    other_tenant_id = uuid4()
    monkeypatch.setattr("airm.api.main.assessment_checkpointer", _fake_postgres_checkpointer)
    app = create_app(_settings())
    submitter_token = _token(
        subject="submitter-a",
        tenant_id=tenant_id,
        roles=["submitter"],
    )
    reviewer_token = _token(
        subject="reviewer-a",
        tenant_id=tenant_id,
        roles=["reviewer"],
    )
    other_token = _token(
        subject="reviewer-b",
        tenant_id=other_tenant_id,
        roles=["reviewer"],
    )
    payload = {
        "name": "Retail credit scoring",
        "business_purpose": "Credit underwriting decisions",
        "business_unit": "Lending",
        "owner": "Use Case Owner",
        "jurisdictions": ["SG"],
        "system_type": "ml",
        "data_used": "Synthetic credit attributes",
        "data_classification": "confidential",
        "customer_facing": True,
        "level_of_autonomy": "assistive",
        "human_involvement": "A human reviews every decision",
    }

    with TestClient(app) as client:
        started = client.post(
            "/use-cases/00000000-0000-0000-0000-000000000001/assessments",
            headers={"Authorization": f"Bearer {submitter_token}"},
            json={"payload": payload},
        )
        assert started.status_code == 200
        assessment_id = started.json()["assessment_id"]

        review_task_id: str | None = None
        for _ in range(100):
            queue = client.get(
                "/reviews?status=pending",
                headers={"Authorization": f"Bearer {reviewer_token}"},
            )
            assert queue.status_code == 200
            if queue.json():
                review_task_id = queue.json()[0]["review_task_id"]
                break
            time.sleep(0.01)
        assert review_task_id is not None

        packet = client.get(
            f"/reviews/{review_task_id}",
            headers={"Authorization": f"Bearer {reviewer_token}"},
        )
        assert packet.status_code == 200
        assert packet.json()["packet"]["assessment_id"] == assessment_id

        cross_tenant = client.get(
            f"/reviews/{review_task_id}",
            headers={"Authorization": f"Bearer {other_token}"},
        )
        assert cross_tenant.status_code == 404

        decided = client.post(
            f"/reviews/{review_task_id}/decision",
            headers={"Authorization": f"Bearer {reviewer_token}"},
            json={
                "decision": "override",
                "reason": "Control function sets a lower residual tier",
                "new_tier": "MEDIUM",
            },
        )
        assert decided.status_code == 200

        inventory = client.get(
            "/inventory",
            headers={"Authorization": f"Bearer {reviewer_token}"},
        )
        assert inventory.status_code == 200
        assert inventory.json()
        assert inventory.json()[0]["review_status"] == "overridden"

        report = client.get(
            f"/assessments/{assessment_id}/report?format=json",
            headers={"Authorization": f"Bearer {submitter_token}"},
        )
        assert report.status_code == 200
        assert report.json()["disclaimer"].startswith("Decision support only")


async def test_p8_interrupt_resume_survives_checkpointer_restart_contract() -> None:
    checkpointer = InMemorySaver()
    gateway: LLMGateway[BaseModel] = LLMGateway(FakeChatProvider())
    graph = create_assessment_graph(checkpointer=checkpointer, gateway=gateway)
    assessment_id = uuid4()
    thread_id = str(assessment_id)
    initial = {
        "assessment_id": assessment_id,
        "tenant_id": uuid4(),
        "use_case_id": uuid4(),
        "corpus_id": uuid4(),
        "payload": {
            "name": "Credit scoring",
            "business_purpose": "Underwriting decision",
            "system_type": "ml",
            "customer_facing": True,
            "human_involvement": "A human reviews every decision",
        },
        "status": "started",
        "retry_count": 0,
    }
    paused = await graph.ainvoke(initial, config={"configurable": {"thread_id": thread_id}})
    assert paused is not None

    resumed_graph = create_assessment_graph(checkpointer=checkpointer, gateway=gateway)
    resumed = await resumed_graph.ainvoke(
        Command(
            resume={
                "decision": "approve",
                "reviewer_subject": "reviewer-a",
                "reason": None,
                "new_tier": None,
            }
        ),
        config={"configurable": {"thread_id": thread_id}},
    )
    assert resumed["status"] == "completed"
