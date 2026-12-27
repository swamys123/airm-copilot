from __future__ import annotations

from datetime import date
from typing import cast

import streamlit as st
from pydantic import ValidationError

from airm.usecases import UseCaseCreate
from console.ui import (
    ALL_ROLES,
    ASSESSMENT_ROLES,
    EVIDENCE_ROLES,
    USE_CASE_ID,
    object_data,
    request_json,
    require_page_roles,
    split_entries,
    text_value,
)

MAX_EVIDENCE_BYTES = 20 * 1024 * 1024


def render_submit() -> None:
    if not require_page_roles("Submit", ALL_ROLES):
        return
    st.title("Submit an AI use case")
    st.caption("Starting an assessment requires: submitter, reviewer, or auditor.")
    st.caption("Complete the required information to start a risk assessment.")

    with st.form("use-case-submission"):
        st.subheader("Required use case details")
        name = st.text_input("Use case name", "Customer-facing GenAI chatbot")
        purpose = st.text_area("Business purpose", "Answer customer fee questions")
        business_unit = st.text_input("Business unit", "Retail")
        owner = st.text_input("Use case owner", str(st.session_state["subject"]))
        system_type = st.selectbox(
            "System type", ["genai", "ml", "rpa", "agent", "rules", "unknown"]
        )
        data_used = st.text_input("Data used", "Synthetic text")
        data_classification = st.selectbox(
            "Data classification",
            ["public", "internal", "confidential", "restricted"],
            index=2,
        )
        autonomy = st.selectbox(
            "Level of autonomy",
            ["none", "assistive", "semi_autonomous", "autonomous"],
            index=1,
        )
        human_involvement = st.text_input(
            "Human involvement",
            "A human reviews every response",
        )

        with st.expander("Additional use case details"):
            jurisdictions = st.text_input("Approved scope (jurisdictions)", "SG")
            dependencies = st.text_area("Dependencies (optional)")
            third_party_providers = st.text_area("Third-party providers (optional)")
            third_party_provider_identifier = st.text_input(
                "Third-party service identifier (if applicable)"
            )
            customer_facing = st.checkbox("Customer-facing", value=True)
            deployment_date = st.date_input("Intended deployment date (optional)", value=None)
            lifecycle_status = st.selectbox(
                "Lifecycle status",
                ["draft", "active", "decommissioned"],
            )
            agent_identifier = st.text_input("Agent identifier (for agent systems)")
            agent_tools = st.text_area("Agent tools or systems (for agent systems)")
            agent_components = st.text_area("Agent components (optional)")
            agent_guardrails = st.text_area("Agent guardrails (for agent systems)")

        submitted = st.form_submit_button("Start assessment", type="primary")

    if submitted:
        payload: dict[str, object] = {
            "name": name,
            "business_purpose": purpose,
            "business_unit": business_unit,
            "owner": owner,
            "jurisdictions": split_entries(jurisdictions),
            "system_type": system_type,
            "data_used": data_used,
            "data_classification": data_classification,
            "dependencies": split_entries(dependencies),
            "third_party_providers": split_entries(third_party_providers),
            "third_party_provider_identifier": third_party_provider_identifier or None,
            "customer_facing": customer_facing,
            "level_of_autonomy": autonomy,
            "human_involvement": human_involvement,
            "intended_deployment_date": (
                cast(date, deployment_date).isoformat() if deployment_date is not None else None
            ),
            "lifecycle_status": lifecycle_status,
            "agent_identifier": agent_identifier or None,
            "agent_tools": split_entries(agent_tools),
            "agent_components": split_entries(agent_components),
            "agent_guardrails": split_entries(agent_guardrails),
        }
        try:
            validated_payload = UseCaseCreate.model_validate(payload).model_dump(mode="json")
        except ValidationError as exc:
            st.error("Check the required fields and additional details.")
            with st.expander("Validation details"):
                st.json(exc.errors(include_input=False), expanded=False)
        else:
            result = request_json(
                "POST",
                f"/use-cases/{USE_CASE_ID}/assessments",
                required_roles=ASSESSMENT_ROLES,
                action="start an assessment",
                json_body={"payload": validated_payload},
            )
            response_data = object_data(result, label="assessment submission")
            if response_data is not None:
                assessment_id = response_data.get("assessment_id")
                status = response_data.get("status")
                if assessment_id is None:
                    st.error("The API did not return an assessment ID.")
                else:
                    st.session_state["latest_assessment_id"] = str(assessment_id)
                    st.success(f"Assessment started - {text_value(status)}.")
                    st.code(str(assessment_id), language=None)
                    st.info("Open Assessment progress and enter this ID to follow the result.")
                    with st.expander("Submission response"):
                        st.json(dict(response_data), expanded=False)

    st.divider()
    st.subheader("Upload supporting evidence")
    st.caption("Evidence upload requires: submitter or reviewer.")
    st.caption(
        "Evidence is currently attached to the demo use case and is not linked to an "
        "assessment ID in this workflow."
    )
    evidence = st.file_uploader("Choose a PDF, Markdown, or text file", type=["pdf", "md", "txt"])
    if evidence is not None:
        st.caption(f"Selected: {evidence.name} ({evidence.size:,} bytes)")
        if evidence.size > MAX_EVIDENCE_BYTES:
            st.error("Evidence files must be no larger than 20 MB.")
        elif st.button("Upload evidence"):
            uploaded = request_json(
                "POST",
                f"/use-cases/{USE_CASE_ID}/evidence",
                required_roles=EVIDENCE_ROLES,
                action="upload evidence",
                files={
                    "file": (
                        evidence.name,
                        evidence.getvalue(),
                        evidence.type or "application/octet-stream",
                    )
                },
            )
            if uploaded is not None:
                upload_data = object_data(uploaded, label="evidence upload")
                if upload_data is not None:
                    st.success(f"Evidence upload status: {text_value(upload_data.get('status'))}.")
                    with st.expander("Evidence upload details"):
                        st.json(dict(upload_data), expanded=False)


render_submit()
