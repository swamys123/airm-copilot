from __future__ import annotations

from uuid import UUID

import pytest
from pydantic import ValidationError

from airm.core.security import create_dev_token, verify_access_token
from airm.evidence import validate_evidence
from airm.usecases import SystemType, UseCaseCreate


def test_dev_jwt_round_trip_derives_tenant_claim() -> None:
    tenant_id = UUID("00000000-0000-0000-0000-000000000001")
    token = create_dev_token(
        subject="submitter-a",
        tenant_id=tenant_id,
        roles=["submitter"],
        secret="test-secret-32-characters-minimum",
    )

    user = verify_access_token(token, secret="test-secret-32-characters-minimum")

    assert user.subject == "submitter-a"
    assert user.tenant_id == tenant_id
    assert user.roles == ["submitter"]


def test_agent_use_case_requires_agent_guardrails() -> None:
    with pytest.raises(ValidationError):
        UseCaseCreate(
            name="Agent",
            business_purpose="Support staff",
            business_unit="Operations",
            owner="Owner",
            system_type=SystemType.AGENT,
            data_used="Synthetic internal documents",
            data_classification="internal",
            level_of_autonomy="assistive",
            human_involvement="Mandatory review",
        )


def test_third_party_use_case_requires_provider_identifier() -> None:
    with pytest.raises(ValidationError):
        UseCaseCreate(
            name="SaaS",
            business_purpose="Summarise documents",
            business_unit="Operations",
            owner="Owner",
            system_type=SystemType.GENAI,
            data_used="Internal documents",
            data_classification="internal",
            third_party_providers=["VendorA"],
            level_of_autonomy="assistive",
            human_involvement="Mandatory review",
        )


def test_evidence_validation_accepts_pdf_and_rejects_large_file() -> None:
    assert (
        validate_evidence(
            filename="model-card.pdf",
            content_type="application/pdf",
            size_bytes=1024,
        )
        == ".pdf"
    )

    with pytest.raises(ValueError, match="20 MB"):
        validate_evidence(
            filename="model-card.pdf",
            content_type="application/pdf",
            size_bytes=21 * 1024 * 1024,
        )
