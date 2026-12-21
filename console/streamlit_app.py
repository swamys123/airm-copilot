from __future__ import annotations

import os
from uuid import UUID

import httpx
import streamlit as st

from airm.core.security import create_dev_token

API_URL = os.getenv("AIRM_API_URL", "http://127.0.0.1:8000")
JWT_SECRET = os.getenv("JWT_SECRET", "dev-secret-key-at-least-32-characters")

st.set_page_config(page_title="AIRM Copilot", layout="wide")
st.sidebar.header("Demo login")
subject = st.sidebar.text_input("Subject", "reviewer@demo.local")
tenant_id = st.sidebar.text_input("Tenant UUID", str(UUID(int=1)))
role = st.sidebar.selectbox("Role", ["submitter", "reviewer", "auditor"])
token = create_dev_token(
    subject=subject,
    tenant_id=UUID(tenant_id),
    roles=[role],
    secret=JWT_SECRET,
)
headers = {"Authorization": f"Bearer {token}"}

tabs = st.tabs(["Submit", "Assessments", "Reviews", "Inventory", "Q&A"])

with tabs[0]:
    st.subheader("Submit AI use case")
    name = st.text_input("Name", "Customer-facing GenAI chatbot")
    purpose = st.text_area("Business purpose", "Answer fee questions")
    system_type = st.selectbox("System type", ["genai", "ml", "rpa", "agent", "rules"])
    if st.button("Start assessment"):
        payload = {
            "name": name,
            "business_purpose": purpose,
            "business_unit": "Retail",
            "owner": subject,
            "jurisdictions": ["SG"],
            "system_type": system_type,
            "data_used": "Synthetic text",
            "data_classification": "confidential",
            "customer_facing": True,
            "level_of_autonomy": "assistive",
            "human_involvement": "A human reviews every response",
        }
        response = httpx.post(
            f"{API_URL}/use-cases/{UUID(int=2)}/assessments",
            headers=headers,
            json={"payload": payload},
            timeout=20,
        )
        st.write(response.json())

    evidence = st.file_uploader("Upload evidence", type=["pdf", "md", "txt"])
    if evidence is not None:
        response = httpx.post(
            f"{API_URL}/use-cases/{UUID(int=2)}/evidence",
            headers=headers,
            files={"file": (evidence.name, evidence.getvalue(), evidence.type)},
            timeout=20,
        )
        st.write(response.json())

with tabs[1]:
    st.subheader("Assessment progress")
    assessment_id = st.text_input("Assessment UUID")
    if assessment_id:
        response = httpx.get(
            f"{API_URL}/assessments/{assessment_id}",
            headers=headers,
            timeout=10,
        )
        st.json(response.json())

with tabs[2]:
    st.subheader("Pending reviews")
    if role == "reviewer":
        response = httpx.get(f"{API_URL}/reviews?status=pending", headers=headers, timeout=10)
        st.json(response.json())

with tabs[3]:
    st.subheader("Inventory")
    if role in {"reviewer", "auditor"}:
        response = httpx.get(f"{API_URL}/inventory", headers=headers, timeout=10)
        st.dataframe(response.json())

with tabs[4]:
    st.subheader("Guidelines Q&A")
    session_id = st.text_input("Session", "demo-session")
    question = st.text_input("Question", "What does MAS expect for HIGH-risk AI?")
    if st.button("Ask"):
        response = httpx.post(
            f"{API_URL}/qa/ask",
            headers=headers,
            json={"session_id": session_id, "question": question},
            timeout=20,
        )
        st.write(response.json().get("answer"))
        for citation in response.json().get("citations", []):
            with st.expander(citation):
                paragraph = httpx.get(
                    f"{API_URL}/corpus/paragraphs/{citation}",
                    timeout=10,
                )
                st.write(
                    paragraph.json().get("text")
                    if paragraph.status_code == 200
                    else "Paragraph text unavailable"
                )
