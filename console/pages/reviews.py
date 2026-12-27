from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import cast

import streamlit as st
from pydantic import ValidationError

from console.ui import (
    ASSESSMENT_ROLES,
    REVIEW_ROLES,
    ReviewDecisionType,
    RiskTier,
    build_review_decision,
    list_data,
    object_data,
    paginated_items,
    render_citations,
    request_json,
    require_page_roles,
    show_full_details,
    text_value,
)


def _mapping(value: object) -> Mapping[str, object]:
    if value is None:
        return {}
    if isinstance(value, dict) and all(isinstance(key, str) for key in value):
        return cast(Mapping[str, object], value)
    st.error("The review packet contains a section with an unexpected response shape.")
    return {}


def _items(value: object) -> Sequence[object]:
    if value is None:
        return []
    if not isinstance(value, list):
        st.error("The review packet contains a list section with an unexpected response shape.")
        return []
    return value


def _queue_label(value: object) -> str:
    record = _mapping(value)
    return (
        f"Assessment {text_value(record.get('assessment_id'))} "
        f"- review {text_value(record.get('review_task_id'))}"
    )


def render_reviews() -> None:
    if not require_page_roles("Review queue", REVIEW_ROLES):
        return
    st.title("Reviewer queue")
    st.caption("Review the assessment summary, inspect supporting detail, then record a decision.")

    notice = st.session_state.pop("review-decision-notice", None)
    if isinstance(notice, str):
        st.success(notice)

    queue_response = request_json(
        "GET",
        "/reviews",
        required_roles=REVIEW_ROLES,
        action="view pending reviews",
        params={"status": "pending"},
    )
    queue = list_data(queue_response, label="review queue")
    if queue is None:
        return
    pending = paginated_items("Pending reviews", queue, key="review-queue")
    if not pending:
        st.info("There are no pending reviews.")
        return

    selected_index = st.selectbox(
        "Select a review",
        options=list(range(len(pending))),
        format_func=lambda index: _queue_label(pending[index]),
        key="selected-review",
    )
    selected = object_data(pending[selected_index], label="review queue item")
    if selected is None:
        return
    review_task_id = text_value(selected.get("review_task_id"), default="")
    assessment_id = text_value(selected.get("assessment_id"), default="")
    if not review_task_id or not assessment_id:
        st.error("The review queue item is missing its review or assessment ID.")
        return

    review_response = request_json(
        "GET",
        f"/reviews/{review_task_id}",
        required_roles=REVIEW_ROLES,
        action="view a review packet",
    )
    review = object_data(review_response, label="review packet")
    if review is None:
        return
    packet = object_data(review.get("packet"), label="review packet details")
    if packet is None:
        return
    assessment_response = request_json(
        "GET",
        f"/assessments/{assessment_id}",
        required_roles=ASSESSMENT_ROLES,
        action="view the related assessment",
    )
    assessment = object_data(assessment_response, label="review assessment")
    if assessment is None:
        return

    _render_packet(packet, assessment)
    _render_decision_form(review_task_id)
    show_full_details("Full review task response", dict(review))


def _render_packet(packet: Mapping[str, object], assessment: Mapping[str, object]) -> None:
    payload = _mapping(assessment.get("payload"))
    st.subheader(text_value(payload.get("name"), default="AI use case"))
    st.write(f"**Purpose:** {text_value(payload.get('business_purpose'))}")
    st.write(f"**Owner:** {text_value(payload.get('owner'))}")

    columns = st.columns(3)
    columns[0].metric("Inherent tier", text_value(packet.get("inherent_tier")))
    columns[1].metric("Residual tier", text_value(packet.get("residual_tier")))
    columns[2].metric(
        "Deployment readiness",
        text_value(packet.get("deployment_readiness")).replace("_", " ").title(),
    )

    identification = _mapping(packet.get("identification"))
    routing = _mapping(packet.get("routing"))
    with st.expander("Identification and assessment path"):
        st.write(
            f"**AI identification:** {text_value(identification.get('is_ai'))} "
            f"({text_value(identification.get('confidence'))} confidence)"
        )
        st.write(text_value(identification.get("rationale")))
        render_citations(identification.get("citations"), key="review-identification")
        st.write(f"**Path:** {text_value(routing.get('path'))}")
        st.write(text_value(routing.get("rationale")))
        render_citations(routing.get("citations"), key="review-routing")

    scores = _items(packet.get("dimension_scores"))
    with st.expander(f"Materiality scores ({len(scores)})"):
        for index, value in enumerate(scores):
            score = _mapping(value)
            st.markdown(
                f"**{text_value(score.get('dimension')).title()}** - "
                f"score {text_value(score.get('score'))}"
            )
            st.write(text_value(score.get("rationale")))
            render_citations(score.get("citations"), key=f"review-score-{index}")
        if not scores:
            st.caption("No materiality scores are included in this packet.")

    controls = _items(packet.get("controls"))
    with st.expander(f"Control expectations ({len(controls)})"):
        for index, value in enumerate(controls):
            control = _mapping(value)
            st.markdown(f"**{text_value(control.get('area')).replace('_', ' ').title()}**")
            st.write(text_value(control.get("expectation")))
            for item in _items(control.get("checklist")):
                st.write(f"- {text_value(item)}")
            render_citations(control.get("para_refs"), key=f"review-control-{index}")
            if index < len(controls) - 1:
                st.divider()
        if not controls:
            st.caption("No control expectations are included in this packet.")

    findings = _items(packet.get("gap_findings"))
    with st.expander(f"Evidence and gap findings ({len(findings)})"):
        for value in findings:
            finding = _mapping(value)
            st.markdown(
                f"**{text_value(finding.get('control_area')).replace('_', ' ').title()}** - "
                f"{text_value(finding.get('status')).title()}"
            )
            if finding.get("critical") is True:
                st.warning("Critical finding")
            if finding.get("quote"):
                st.write(f"> {text_value(finding.get('quote'))}")
            if finding.get("chunk_id"):
                st.caption(f"Evidence chunk: {text_value(finding.get('chunk_id'))}")
        if not findings:
            st.caption("No gap findings are included in this packet.")

    unverified = _items(packet.get("unverified_items"))
    with st.expander(f"Unverified items ({len(unverified)})"):
        for value in unverified:
            item = _mapping(value)
            st.warning(text_value(item.get("item_id")))
            if item.get("failed_citations"):
                st.write(f"Failed citations: {text_value(item.get('failed_citations'))}")
            if item.get("failed_quotes"):
                st.write(f"Failed evidence quotes: {text_value(item.get('failed_quotes'))}")
        if not unverified:
            st.caption("No unverified items are included in this packet.")

    with st.expander("Methodology and corpus versions"):
        st.write(f"**Methodology:** {text_value(packet.get('methodology_version'))}")
        st.write(f"**Corpus ID:** {text_value(packet.get('corpus_id'))}")

    show_full_details("Full review packet", dict(packet))


def _render_decision_form(review_task_id: str) -> None:
    st.subheader("Record reviewer decision")
    decision_values: list[ReviewDecisionType] = [
        "approve",
        "override",
        "request_info",
        "reject",
    ]
    with st.form(f"decision-{review_task_id}"):
        decision = st.selectbox(
            "Decision",
            options=decision_values,
            format_func=lambda value: value.replace("_", " ").title(),
            key=f"decision-choice-{review_task_id}",
        )
        reason: str | None = None
        new_tier: RiskTier | None = None
        if decision in {"override", "reject"}:
            reason = st.text_area("Reason (required)", key=f"decision-reason-{review_task_id}")
        elif decision == "request_info":
            reason = st.text_area(
                "Questions for the submitter (required)",
                key=f"decision-questions-{review_task_id}",
            )
        if decision == "override":
            new_tier = cast(
                RiskTier,
                st.selectbox(
                    "New residual tier",
                    ["LOW", "MEDIUM", "HIGH"],
                    key=f"decision-tier-{review_task_id}",
                ),
            )
        submitted = st.form_submit_button("Submit decision", type="primary")

    if not submitted:
        return
    try:
        decision_payload = build_review_decision(
            decision,
            reason=reason,
            new_tier=new_tier,
        )
    except ValidationError as exc:
        st.error("Complete the required decision details before submitting.")
        with st.expander("Validation details"):
            st.json(exc.errors(include_input=False), expanded=False)
        return

    result = request_json(
        "POST",
        f"/reviews/{review_task_id}/decision",
        required_roles=REVIEW_ROLES,
        action="submit a reviewer decision",
        json_body=decision_payload,
    )
    response_data = object_data(result, label="review decision")
    if response_data is not None:
        st.session_state["review-decision-notice"] = (
            f"Decision submitted: {text_value(response_data.get('decision')).replace('_', ' ')}."
        )
        st.rerun()


render_reviews()
