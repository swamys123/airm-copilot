from __future__ import annotations

from collections.abc import Mapping
from typing import cast
from uuid import UUID

import streamlit as st

from console.ui import (
    ASSESSMENT_ROLES,
    object_data,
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
    st.error("The assessment contains a section with an unexpected response shape.")
    return {}


def _items(value: object) -> list[object]:
    if value is None:
        return []
    if not isinstance(value, list):
        st.error("The assessment contains a list section with an unexpected response shape.")
        return []
    return value


def render_assessment() -> None:
    if not require_page_roles("Assessment progress", ASSESSMENT_ROLES):
        return
    st.title("Assessment progress")
    st.caption("Review the current stage and open a section for supporting detail.")

    assessment_id = st.text_input(
        "Assessment ID",
        value=str(st.session_state.get("latest_assessment_id", "")),
    )
    if not assessment_id:
        st.info("Enter an assessment ID, or submit a use case first.")
        return
    try:
        parsed_id = UUID(assessment_id)
    except ValueError:
        st.error("Enter a valid assessment UUID.")
        return

    if st.button("Refresh assessment", type="primary"):
        st.session_state["latest_assessment_id"] = str(parsed_id)
    result = request_json(
        "GET",
        f"/assessments/{parsed_id}",
        required_roles=ASSESSMENT_ROLES,
        action="view assessment progress",
    )
    assessment = object_data(result, label="assessment")
    if assessment is None:
        return

    _render_progress(assessment)
    _render_assessment_sections(assessment)

    if st.button("Load cited assessment report"):
        report = request_json(
            "GET",
            f"/assessments/{parsed_id}/report",
            required_roles=ASSESSMENT_ROLES,
            action="load the assessment report",
            params={"format": "json"},
        )
        report_data = object_data(report, label="assessment report")
        if report_data is not None:
            st.session_state[f"report-{parsed_id}"] = dict(report_data)

    report_data = st.session_state.get(f"report-{parsed_id}")
    if isinstance(report_data, dict):
        _render_report(cast(Mapping[str, object], report_data))


def _render_progress(assessment: Mapping[str, object]) -> None:
    status = text_value(assessment.get("status"), default="unknown")
    payload = _mapping(assessment.get("payload"))
    st.subheader(text_value(payload.get("name"), default="Assessment"))
    st.metric("Current status", status.replace("_", " ").title())
    progress_by_status = {
        "started": (0.1, "Assessment started"),
        "running": (0.45, "Assessment is running"),
        "pending_review": (0.8, "Waiting for reviewer decision"),
        "completed": (1.0, "Assessment completed"),
    }
    if status in progress_by_status:
        progress, label = progress_by_status[status]
        st.progress(progress, text=label)
    elif status == "failed":
        st.error(f"Assessment failed: {text_value(assessment.get('error'))}")
    else:
        st.caption("The API reports a coarse workflow status; refresh to check for changes.")

    columns = st.columns(3)
    columns[0].metric("Inherent tier", text_value(assessment.get("inherent_tier")))
    columns[1].metric("Residual tier", text_value(assessment.get("residual_tier")))
    columns[2].metric(
        "Deployment readiness",
        text_value(assessment.get("deployment_readiness")).replace("_", " ").title(),
    )


def _render_assessment_sections(assessment: Mapping[str, object]) -> None:
    payload = _mapping(assessment.get("payload"))
    with st.expander("Use case", expanded=True):
        st.write(f"**Purpose:** {text_value(payload.get('business_purpose'))}")
        st.write(f"**System type:** {text_value(payload.get('system_type'))}")
        st.write(f"**Owner:** {text_value(payload.get('owner'))}")
        show_full_details("All submitted use case fields", dict(payload))

    identification = _mapping(assessment.get("identification"))
    routing = _mapping(assessment.get("routing"))
    with st.expander("Identification and assessment path"):
        if identification:
            st.write(
                f"**AI identification:** {text_value(identification.get('is_ai'))} "
                f"({text_value(identification.get('confidence'))} confidence)"
            )
            st.write(text_value(identification.get("rationale")))
            render_citations(identification.get("citations"), key="assessment-identification")
        if routing:
            st.write(f"**Assessment path:** {text_value(routing.get('path'))}")
            st.write(text_value(routing.get("rationale")))
            render_citations(routing.get("citations"), key="assessment-routing")
        if not identification and not routing:
            st.caption("These results will appear when the assessment reaches this stage.")

    scores = _items(assessment.get("dimension_scores"))
    with st.expander(f"Materiality scores ({len(scores)})"):
        if not scores:
            st.caption("Materiality scores are not available yet.")
        for index, value in enumerate(scores):
            score = _mapping(value)
            st.markdown(
                f"**{text_value(score.get('dimension')).title()}** - "
                f"score {text_value(score.get('score'))}"
            )
            st.write(text_value(score.get("rationale")))
            render_citations(score.get("citations"), key=f"assessment-score-{index}")

    controls = _items(assessment.get("controls"))
    with st.expander(f"Control expectations ({len(controls)})"):
        if not controls:
            st.caption("Control expectations are not available yet.")
        for index, value in enumerate(controls):
            control = _mapping(value)
            st.markdown(f"**{text_value(control.get('area')).replace('_', ' ').title()}**")
            st.write(text_value(control.get("expectation")))
            checklist = _items(control.get("checklist"))
            if checklist:
                for item in checklist:
                    st.write(f"- {text_value(item)}")
            render_citations(control.get("para_refs"), key=f"assessment-control-{index}")
            if index < len(controls) - 1:
                st.divider()

    gaps = _items(assessment.get("gap_findings"))
    with st.expander(f"Evidence and control findings ({len(gaps)})"):
        if not gaps:
            st.caption("No findings are available yet.")
        for value in gaps:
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

    unverified = _items(assessment.get("verification_failures"))
    with st.expander(f"Unverified items ({len(unverified)})"):
        if not unverified:
            st.caption("No unverified items are currently reported.")
        for value in unverified:
            st.warning(text_value(_mapping(value).get("item_id")))
            details = _mapping(value)
            if details.get("failed_citations"):
                st.write(f"Failed citations: {text_value(details.get('failed_citations'))}")
            if details.get("failed_quotes"):
                st.write(f"Failed evidence quotes: {text_value(details.get('failed_quotes'))}")

    with st.expander("Methodology and corpus versions"):
        st.write(f"**Methodology:** {text_value(assessment.get('methodology_version'))}")
        st.write(f"**Corpus ID:** {text_value(assessment.get('corpus_id'))}")

    show_full_details("Full assessment response", dict(assessment))


def _render_report(report: Mapping[str, object]) -> None:
    st.subheader("Assessment report")
    columns = st.columns(3)
    columns[0].metric("Inherent tier", text_value(report.get("inherent_tier")))
    columns[1].metric("Residual tier", text_value(report.get("residual_tier")))
    columns[2].metric("Readiness", text_value(report.get("deployment_readiness")))
    st.caption(text_value(report.get("disclaimer")))
    show_full_details("Report citations, milestones, and remaining details", dict(report))


render_assessment()
