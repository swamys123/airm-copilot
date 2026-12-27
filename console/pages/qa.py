from __future__ import annotations

import streamlit as st
from pydantic import ValidationError

from console.ui import (
    ALL_ROLES,
    QAResponse,
    render_citations,
    request_json,
    require_page_roles,
    show_full_details,
)


def render_qa() -> None:
    if not require_page_roles("Guidelines Q&A", ALL_ROLES):
        return
    st.title("Guidelines Q&A")
    st.caption(
        "Ask a question about the Guidelines. Answers include expandable paragraph citations."
    )

    with st.form("guidelines-question"):
        session_id = st.text_input("Conversation name", "demo-session")
        question = st.text_area(
            "Question",
            "What does MAS expect for HIGH-risk AI?",
        )
        submitted = st.form_submit_button("Ask", type="primary")

    if submitted:
        st.session_state.pop("latest-qa-response", None)
        if not session_id.strip() or not question.strip():
            st.error("Enter both a conversation name and a question.")
        else:
            result = request_json(
                "POST",
                "/qa/ask",
                required_roles=ALL_ROLES,
                action="ask a Guidelines question",
                json_body={"session_id": session_id, "question": question},
            )
            if result is not None:
                try:
                    st.session_state["latest-qa-response"] = QAResponse.model_validate(result)
                except ValidationError as exc:
                    st.error("The Q&A response did not match the expected answer format.")
                    with st.expander("Response validation details"):
                        st.json(exc.errors(include_input=False), expanded=False)

    response = st.session_state.get("latest-qa-response")
    if not isinstance(response, QAResponse):
        return
    st.subheader("Answer")
    st.write(response.answer)
    if response.citations:
        st.subheader("Citations")
        render_citations(response.citations, key="qa-citation")
    else:
        st.info("No paragraph citations were returned for this answer.")
    show_full_details("Full Q&A response", response.model_dump(mode="json"))


render_qa()
