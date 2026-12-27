from __future__ import annotations

import json
import math
import os
from collections.abc import Mapping, Sequence
from typing import Literal, cast
from uuid import UUID

import httpx
import streamlit as st
from pydantic import BaseModel, model_validator

API_URL = os.getenv("AIRM_API_URL", "http://127.0.0.1:8000")
USE_CASE_ID = UUID(int=2)

ReviewDecisionType = Literal["approve", "override", "request_info", "reject"]
RiskTier = Literal["LOW", "MEDIUM", "HIGH"]
Role = Literal["submitter", "reviewer", "auditor"]

ALL_ROLES: tuple[Role, ...] = ("submitter", "reviewer", "auditor")
ASSESSMENT_ROLES: tuple[Role, ...] = ALL_ROLES
EVIDENCE_ROLES: tuple[Role, ...] = ("submitter", "reviewer")
REVIEW_ROLES: tuple[Role, ...] = ("reviewer",)
INVENTORY_ROLES: tuple[Role, ...] = ("reviewer", "auditor")


class QAResponse(BaseModel):
    session_id: str
    answer: str
    citations: list[str]


class ReviewDecisionSubmission(BaseModel):
    decision: ReviewDecisionType
    reason: str | None = None
    new_tier: RiskTier | None = None

    @model_validator(mode="after")
    def validate_decision_details(self) -> ReviewDecisionSubmission:
        if self.decision in {"override", "reject"} and (
            self.reason is None or not self.reason.strip()
        ):
            raise ValueError(f"{self.decision} requires a reason")
        if self.decision == "request_info" and (self.reason is None or not self.reason.strip()):
            raise ValueError("request_info requires questions for the submitter")
        if self.decision == "override" and self.new_tier is None:
            raise ValueError("override requires a new tier")
        return self


def build_review_decision(
    decision: ReviewDecisionType,
    *,
    reason: str | None = None,
    new_tier: RiskTier | None = None,
) -> dict[str, object]:
    return ReviewDecisionSubmission(
        decision=decision,
        reason=reason,
        new_tier=new_tier,
    ).model_dump(exclude_none=True)


def format_roles(required_roles: Sequence[Role]) -> str:
    if len(required_roles) == 1:
        return required_roles[0]
    if len(required_roles) == 2:
        return f"{required_roles[0]} or {required_roles[1]}"
    return f"{', '.join(required_roles[:-1])}, or {required_roles[-1]}"


def role_denial_message(
    current_role: object,
    required_roles: Sequence[Role],
    *,
    action: str,
) -> str | None:
    if isinstance(current_role, str) and current_role in required_roles:
        return None
    role_name = current_role if isinstance(current_role, str) else "unknown"
    return (
        f"Role '{role_name}' cannot {action}. "
        f"Required role{'s' if len(required_roles) != 1 else ''}: "
        f"{format_roles(required_roles)}."
    )


def require_page_roles(page_name: str, required_roles: Sequence[Role]) -> bool:
    st.caption(
        f"Page access requires role{'s' if len(required_roles) != 1 else ''}: "
        f"{format_roles(required_roles)}."
    )
    denial = role_denial_message(
        st.session_state.get("role"),
        required_roles,
        action=f"access the {page_name} page",
    )
    if denial is not None:
        st.error(denial)
        return False
    return True


def request_json(
    method: str,
    path: str,
    *,
    required_roles: Sequence[Role],
    action: str,
    json_body: Mapping[str, object] | None = None,
    params: Mapping[str, str] | None = None,
    files: Mapping[str, tuple[str, bytes, str]] | None = None,
) -> object | None:
    denial = role_denial_message(
        st.session_state.get("role"),
        required_roles,
        action=action,
    )
    if denial is not None:
        st.error(denial)
        return None

    try:
        response = httpx.request(
            method,
            f"{API_URL}{path}",
            headers=st.session_state.get("auth_headers", {}),
            json=json_body,
            params=params,
            files=files,
            timeout=30,
        )
        response.raise_for_status()
    except httpx.HTTPStatusError as exc:
        try:
            detail = exc.response.json()
        except ValueError:
            detail = exc.response.text
        if isinstance(detail, dict) and "detail" in detail:
            detail = detail["detail"]
        st.error(f"API request failed ({exc.response.status_code}): {detail}")
        return None
    except httpx.RequestError as exc:
        st.error(f"Could not reach the API at {API_URL}: {exc}")
        return None

    try:
        decoded: object = response.json()
        return decoded
    except ValueError:
        st.error("The API returned a response that was not valid JSON.")
        return None


def object_data(value: object, *, label: str) -> Mapping[str, object] | None:
    if value is None:
        return None
    if not isinstance(value, dict) or not all(isinstance(key, str) for key in value):
        st.error(f"The API returned an unexpected {label} response.")
        return None
    return cast(Mapping[str, object], value)


def list_data(value: object, *, label: str) -> Sequence[object] | None:
    if value is None:
        return None
    if not isinstance(value, list):
        st.error(f"The API returned an unexpected {label} response.")
        return None
    return value


def text_value(value: object, *, default: str = "—") -> str:
    if value is None or value == "":
        return default
    if isinstance(value, (str, int, float, bool)):
        return str(value)
    return json.dumps(value, ensure_ascii=True)


def split_entries(value: str) -> list[str]:
    return [entry.strip() for entry in value.replace(",", "\n").splitlines() if entry.strip()]


def page_slice(
    items: Sequence[object], *, page: int, page_size: int
) -> tuple[list[object], int, int]:
    if page_size < 1:
        raise ValueError("page_size must be greater than zero")
    page_count = max(1, math.ceil(len(items) / page_size))
    current_page = min(max(page, 1), page_count)
    start = (current_page - 1) * page_size
    return list(items[start : start + page_size]), current_page, page_count


def paginated_items(
    label: str,
    items: Sequence[object],
    *,
    key: str,
    page_size: int = 8,
) -> list[object]:
    page_count = max(1, math.ceil(len(items) / page_size))
    page_key = f"{key}-page"
    if int(st.session_state.get(page_key, 1)) > page_count:
        st.session_state[page_key] = 1
    if page_count > 1:
        st.number_input(
            f"{label} page",
            min_value=1,
            max_value=page_count,
            step=1,
            key=page_key,
        )
    current_page = int(st.session_state.get(page_key, 1))
    visible, current_page, page_count = page_slice(
        items,
        page=current_page,
        page_size=page_size,
    )
    if items:
        start = (current_page - 1) * page_size + 1
        end = min(start + len(visible) - 1, len(items))
        st.caption(f"Showing {start}–{end} of {len(items)} · page {current_page} of {page_count}")
    else:
        st.caption("No items to display.")
    return visible


def show_full_details(label: str, value: object) -> None:
    with st.expander(label):
        st.json(value, expanded=False)


def render_citations(references: object, *, key: str) -> None:
    if not isinstance(references, list):
        return
    for index, reference in enumerate(references):
        if not isinstance(reference, str) or not reference.strip():
            continue
        cache_key = f"paragraph-{reference}"
        with st.expander(f"Guideline paragraph {reference}"):
            paragraph_cache = st.session_state.setdefault("paragraph_cache", {})
            if st.button("Load cited paragraph", key=f"{key}-{index}-{reference}"):
                paragraph = request_json(
                    "GET",
                    f"/corpus/paragraphs/{reference}",
                    required_roles=ALL_ROLES,
                    action="load cited paragraph text",
                )
                paragraph_data = object_data(paragraph, label="paragraph")
                if paragraph_data is not None:
                    paragraph_cache[cache_key] = paragraph_data.get("text")
            if cache_key in paragraph_cache:
                st.write(text_value(paragraph_cache[cache_key]))
