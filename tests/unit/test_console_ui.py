from __future__ import annotations

import sys
from pathlib import Path
from unittest.mock import patch

import pytest
from console.ui import (
    REVIEW_ROLES,
    build_review_decision,
    page_slice,
    role_denial_message,
)
from pydantic import ValidationError
from streamlit.testing.v1 import AppTest

from airm.core.config import get_settings


class _EmptyResponse:
    def raise_for_status(self) -> None:
        return None

    def json(self) -> list[object]:
        return []


def test_fr_hitl_03_approve_does_not_require_a_reason() -> None:
    assert build_review_decision("approve") == {"decision": "approve"}


@pytest.mark.parametrize("decision", ["reject", "override"])
def test_fr_hitl_03_reject_and_override_require_a_reason(decision: str) -> None:
    with pytest.raises(ValidationError):
        build_review_decision(decision)  # type: ignore[arg-type]


def test_fr_hitl_03_override_requires_a_tier_and_rejection_keeps_reason() -> None:
    with pytest.raises(ValidationError):
        build_review_decision("override", reason="Control function decision")

    assert build_review_decision("reject", reason="Material evidence is missing") == {
        "decision": "reject",
        "reason": "Material evidence is missing",
    }


def test_fr_hitl_03_request_info_requires_submitter_questions() -> None:
    with pytest.raises(ValidationError):
        build_review_decision("request_info")

    assert build_review_decision(
        "request_info",
        reason="Please provide the validation results.",
    ) == {
        "decision": "request_info",
        "reason": "Please provide the validation results.",
    }


def test_page_slice_clamps_page_and_keeps_boundaries() -> None:
    items = list(range(11))

    visible, current_page, page_count = page_slice(items, page=2, page_size=5)

    assert visible == [5, 6, 7, 8, 9]
    assert current_page == 2
    assert page_count == 3

    last_page, current_page, page_count = page_slice(items, page=10, page_size=5)
    assert last_page == [10]
    assert current_page == 3
    assert page_count == 3


def test_page_slice_empty_results_have_one_empty_page() -> None:
    visible, current_page, page_count = page_slice([], page=1, page_size=8)

    assert visible == []
    assert current_page == 1
    assert page_count == 1


def test_page_slice_rejects_non_positive_page_size() -> None:
    with pytest.raises(ValueError, match="page_size"):
        page_slice([1], page=1, page_size=0)


def test_fr_hitl_05_role_denial_names_the_required_roles() -> None:
    assert role_denial_message(
        "auditor",
        ("submitter", "reviewer"),
        action="upload evidence",
    ) == ("Role 'auditor' cannot upload evidence. Required roles: submitter or reviewer.")
    assert (
        role_denial_message(
            "reviewer",
            REVIEW_ROLES,
            action="submit a reviewer decision",
        )
        is None
    )


def test_fr_hitl_05_page_guard_shows_error_for_invalid_role() -> None:
    app = AppTest.from_string(
        "import streamlit as st\n"
        "from console.ui import REVIEW_ROLES, require_page_roles\n"
        "st.session_state['role'] = 'submitter'\n"
        "require_page_roles('Review queue', REVIEW_ROLES)\n"
    ).run()

    assert any("Required role: reviewer." in error.value for error in app.error)
    assert any("Page access requires role: reviewer." in caption.value for caption in app.caption)


def test_fr_hitl_05_request_preflight_blocks_invalid_role_before_network() -> None:
    app_source = (
        "import streamlit as st\n"
        "from console.ui import request_json\n"
        "st.session_state['role'] = 'auditor'\n"
        "request_json(\n"
        "    'POST', '/use-cases/demo/evidence',\n"
        "    required_roles=('submitter', 'reviewer'), action='upload evidence'\n"
        ")\n"
    )
    with patch("httpx.request") as api_request:
        app = AppTest.from_string(app_source).run()

    api_request.assert_not_called()
    assert any("Role 'auditor' cannot upload evidence." in error.value for error in app.error)


def test_console_pages_render_with_reviewer_navigation(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("JWT_SECRET", "test-secret-key-at-least-32-characters")
    get_settings.cache_clear()
    project_root = Path(__file__).parents[2].resolve()
    original_path = sys.path.copy()
    saved_console_modules = {
        name: module
        for name, module in sys.modules.items()
        if name == "console" or name.startswith("console.")
    }
    try:
        sys.path[:] = [entry for entry in sys.path if Path(entry or ".").resolve() != project_root]
        for name in saved_console_modules:
            sys.modules.pop(name, None)
        with patch("httpx.request", return_value=_EmptyResponse()):
            app = AppTest.from_file(project_root / "console/streamlit_app.py")
            app.session_state["demo-role"] = "reviewer"
            app.run()
            assert not app.exception
            assert [element.value for element in app.title] == ["Submit an AI use case"]
            for page_path, expected_title in [
                ("pages/assessment.py", "Assessment progress"),
                ("pages/reviews.py", "Reviewer queue"),
                ("pages/inventory.py", "AI inventory"),
                ("pages/qa.py", "Guidelines Q&A"),
            ]:
                app.switch_page(page_path).run()
                assert not app.exception, (page_path, app.exception)
                assert expected_title in [element.value for element in app.title]
    finally:
        for name in list(sys.modules):
            if name == "console" or name.startswith("console."):
                sys.modules.pop(name, None)
        sys.modules.update(saved_console_modules)
        sys.path[:] = original_path
        get_settings.cache_clear()
