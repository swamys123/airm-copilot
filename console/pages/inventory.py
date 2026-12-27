from __future__ import annotations

from collections.abc import Mapping
from typing import cast

import streamlit as st

from console.ui import (
    INVENTORY_ROLES,
    list_data,
    object_data,
    paginated_items,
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
    st.error("The inventory response contains an unexpected record shape.")
    return {}


def render_inventory() -> None:
    if not require_page_roles("AI inventory", INVENTORY_ROLES):
        return
    st.title("AI inventory")
    st.caption("Approved use cases recorded in the tenant inventory.")

    response = request_json(
        "GET",
        "/inventory",
        required_roles=INVENTORY_ROLES,
        action="view the AI inventory",
    )
    records = list_data(response, label="inventory")
    if records is None:
        return
    visible = paginated_items("Inventory", records, key="inventory")
    if not visible:
        st.info("No approved use cases are currently recorded in the inventory.")
        return

    table: list[dict[str, str]] = []
    for value in visible:
        record = _mapping(value)
        materiality = _mapping(record.get("materiality"))
        table.append(
            {
                "Use case": text_value(record.get("name")),
                "Model type": text_value(record.get("model_type")),
                "Inherent": text_value(materiality.get("inherent")),
                "Residual": text_value(materiality.get("residual")),
                "Review status": text_value(record.get("review_status")),
                "Version": text_value(record.get("version")),
            }
        )
    st.dataframe(table, hide_index=True, use_container_width=True)

    for value in visible:
        record = object_data(value, label="inventory record")
        if record is None:
            continue
        title = text_value(record.get("name"), default="AI use case")
        with st.expander(f"{title} - version {text_value(record.get('version'))}"):
            materiality = _mapping(record.get("materiality"))
            st.write(f"**Purpose:** {text_value(record.get('purpose_and_description'))}")
            st.write(f"**Scope:** {text_value(record.get('approved_scope_of_use'))}")
            st.write(f"**Data used:** {text_value(record.get('data_used'))}")
            st.write(
                f"**Materiality:** inherent {text_value(materiality.get('inherent'))}, "
                f"residual {text_value(materiality.get('residual'))}"
            )
            st.write(f"**Review status:** {text_value(record.get('review_status'))}")
            show_full_details("All inventory fields", dict(record))


render_inventory()
