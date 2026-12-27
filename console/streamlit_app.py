from __future__ import annotations

import sys
from pathlib import Path
from uuid import UUID

import streamlit as st

from airm.core.security import create_dev_token_from_settings

project_root = str(Path(__file__).resolve().parents[1])
if project_root not in sys.path:
    sys.path.insert(0, project_root)


st.set_page_config(page_title="AIRM Copilot", layout="wide")

st.sidebar.header("Demo login")
subject = st.sidebar.text_input("Subject", "reviewer@demo.local")
tenant_text = st.sidebar.text_input("Tenant UUID", str(UUID(int=1)))
role = st.sidebar.selectbox("Role", ["submitter", "reviewer", "auditor"], key="demo-role")

try:
    tenant_id = UUID(tenant_text)
except ValueError:
    st.sidebar.error("Enter a valid tenant UUID.")
    st.stop()

token = create_dev_token_from_settings(
    subject=subject,
    tenant_id=tenant_id,
    roles=[role],
)
st.session_state["subject"] = subject
st.session_state["role"] = role
st.session_state["auth_headers"] = {"Authorization": f"Bearer {token}"}

pages: dict[str, list[st.Page]] = {
    "Assessment": [
        st.Page("pages/submit.py", title="Submit"),
        st.Page("pages/assessment.py", title="Assessment progress"),
        st.Page("pages/qa.py", title="Guidelines Q&A"),
    ]
}
if role == "reviewer":
    pages["Control function"] = [st.Page("pages/reviews.py", title="Review queue")]
if role in {"reviewer", "auditor"}:
    pages["Inventory"] = [st.Page("pages/inventory.py", title="AI inventory")]

navigation = st.navigation(pages)
navigation.run()
