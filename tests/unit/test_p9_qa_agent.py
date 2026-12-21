from __future__ import annotations

from pathlib import Path
from uuid import uuid4

import yaml
from fastapi.testclient import TestClient

from airm.api.main import create_app
from airm.core.config import Settings
from airm.core.security import create_dev_token
from airm.graphs.qa.tools import QAToolContext, build_qa_tools


def _settings() -> Settings:
    from pydantic import SecretStr

    return Settings(
        environment="test",
        jwt_secret=SecretStr("test-secret-key-at-least-32-characters"),
        llm_provider="fake",
        _env_file=None,
    )


def _token(*, subject: str, tenant_id: object, roles: list[str]) -> str:
    return create_dev_token(
        subject=subject,
        tenant_id=tenant_id,  # type: ignore[arg-type]
        roles=roles,  # type: ignore[arg-type]
        secret="test-secret-key-at-least-32-characters",
    )


def test_p9_role_allow_list_has_no_write_tools() -> None:
    tenant_id = uuid4()
    submitter_tools = build_qa_tools(
        QAToolContext(tenant_id=tenant_id, roles=frozenset({"submitter"}))
    )
    reviewer_tools = build_qa_tools(
        QAToolContext(tenant_id=tenant_id, roles=frozenset({"reviewer"}))
    )

    assert {tool.name for tool in submitter_tools} == {
        "search_guidelines",
        "get_paragraph",
    }
    assert {tool.name for tool in reviewer_tools} == {
        "search_guidelines",
        "get_paragraph",
        "search_inventory",
    }
    assert all(
        "write" not in tool.name.lower()
        and "delete" not in tool.name.lower()
        and "update" not in tool.name.lower()
        for tool in reviewer_tools
    )


def test_p9_qa_endpoint_cites_guidelines_and_returns_tenant_scoped_not_found() -> None:
    tenant_id = uuid4()
    other_tenant_id = uuid4()
    app = create_app(_settings())
    app.state.qa_corpus_chunks = (
        {
            "para_ref": "5.19",
            "text": "Governance and oversight expectations require deployment controls.",
            "section": "5",
        },
        {
            "para_ref": "5.3",
            "text": "Board and senior management oversight should be proportionate.",
            "section": "5",
        },
    )
    token = _token(subject="qa-user", tenant_id=tenant_id, roles=["submitter"])
    other_token = _token(
        subject="other-user",
        tenant_id=other_tenant_id,
        roles=["submitter"],
    )

    with TestClient(app) as client:
        grounded = client.post(
            "/qa/ask",
            headers={"Authorization": f"Bearer {token}"},
            json={"session_id": "tenant-session", "question": "What is paragraph 5.19?"},
        )
        assert grounded.status_code == 200
        assert grounded.json()["citations"] == ["5.19"]

        out_of_scope = client.post(
            "/qa/ask",
            headers={"Authorization": f"Bearer {token}"},
            json={"session_id": "tenant-session", "question": "What is the tax rate in Mars?"},
        )
        assert out_of_scope.status_code == 200
        assert out_of_scope.json()["answer"] == "not found in the Guidelines"

        for index in range(12):
            response = client.post(
                "/qa/ask",
                headers={"Authorization": f"Bearer {token}"},
                json={"session_id": "bounded", "question": f"question {index}"},
            )
            assert response.status_code == 200
        assert len(app.state.qa_sessions[(tenant_id, "bounded")]) == 10

        cross_tenant = client.post(
            "/qa/ask",
            headers={"Authorization": f"Bearer {other_token}"},
            json={"session_id": "tenant-session", "question": "What is paragraph 5.19?"},
        )
        assert cross_tenant.status_code == 200
        assert (other_tenant_id, "tenant-session") in app.state.qa_sessions
        assert (tenant_id, "tenant-session") in app.state.qa_sessions


def test_p9_qa_golden_set_has_out_of_scope_cases() -> None:
    path = Path("eval/golden/qa.yaml")
    cases = yaml.safe_load(path.read_text(encoding="utf-8"))
    assert len(cases) >= 20
    assert len([case for case in cases if case["expected"] == "not_found"]) >= 5
