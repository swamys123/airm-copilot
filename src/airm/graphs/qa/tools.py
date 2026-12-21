from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Annotated
from uuid import UUID

from langchain_core.tools import StructuredTool
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from airm.db.models import Corpus, GuidelineChunk, InventoryRecord


@dataclass(frozen=True)
class QAToolContext:
    tenant_id: UUID
    roles: frozenset[str]
    session: AsyncSession | None = None
    corpus_chunks: tuple[dict[str, object], ...] = ()


def build_qa_tools(context: QAToolContext) -> list[StructuredTool]:
    async def search_guidelines(query: str, k: Annotated[int, "Maximum results"] = 5) -> str:
        limit = max(1, min(k, 10))
        if "User question:" in query:
            query = query.rsplit("User question:", 1)[-1].strip()
        if context.corpus_chunks:
            lowered = query.lower()
            matches = [
                chunk
                for chunk in context.corpus_chunks
                if lowered in str(chunk.get("text", "")).lower()
                or lowered in str(chunk.get("para_ref", "")).lower()
                or str(chunk.get("para_ref", "")).lower() in lowered
            ]
            return json.dumps(
                [
                    {
                        "para_ref": chunk["para_ref"],
                        "text": chunk["text"],
                        "section": chunk.get("section"),
                    }
                    for chunk in matches[:limit]
                ]
            )

        if context.session is None:
            return "[]"
        result = await context.session.execute(
            select(GuidelineChunk)
            .join(Corpus, GuidelineChunk.corpus_id == Corpus.id)
            .where(Corpus.is_active.is_(True))
            .where(GuidelineChunk.tenant_id.is_(None))
            .where(GuidelineChunk.full_text.ilike(f"%{query}%"))
            .limit(limit)
        )
        chunks = result.scalars().all()
        if not chunks:
            return "[]"
        return json.dumps(
            [
                {
                    "para_ref": chunk.para_ref,
                    "text": chunk.full_text,
                    "section": chunk.section,
                }
                for chunk in chunks
            ]
        )

    async def get_paragraph(para_ref: str) -> str:
        for chunk in context.corpus_chunks:
            if str(chunk.get("para_ref")) == para_ref:
                return json.dumps(
                    {
                        "para_ref": para_ref,
                        "text": chunk["text"],
                        "section": chunk.get("section"),
                    }
                )
        if context.session is None:
            return "{}"
        result = await context.session.execute(
            select(GuidelineChunk)
            .join(Corpus, GuidelineChunk.corpus_id == Corpus.id)
            .where(Corpus.is_active.is_(True))
            .where(GuidelineChunk.tenant_id.is_(None))
            .where(GuidelineChunk.para_ref == para_ref)
        )
        chunk_model = result.scalar_one_or_none()
        if chunk_model is None:
            return "{}"
        return json.dumps(
            {
                "para_ref": chunk_model.para_ref,
                "text": chunk_model.full_text,
                "section": chunk_model.section,
            }
        )

    async def search_inventory(query: str, k: Annotated[int, "Maximum results"] = 5) -> str:
        if not context.roles.intersection({"reviewer", "auditor"}):
            return "[]"
        if context.session is None:
            return "[]"
        limit = max(1, min(k, 10))
        result = await context.session.execute(
            select(InventoryRecord)
            .where(InventoryRecord.tenant_id == context.tenant_id)
            .order_by(InventoryRecord.created_at.desc())
            .limit(limit)
        )
        records = result.scalars().all()
        lowered = query.lower()
        matches = [record for record in records if lowered in json.dumps(record.payload).lower()]
        return json.dumps(
            [
                {
                    "inventory_id": str(record.id),
                    "use_case_id": str(record.use_case_id),
                    "payload": record.payload,
                }
                for record in (matches or records[:limit])
            ]
        )

    tools: list[StructuredTool] = [
        StructuredTool.from_function(
            coroutine=search_guidelines,
            name="search_guidelines",
            description="Search tenant-safe MAS AI Risk Management Guidelines.",
        ),
        StructuredTool.from_function(
            coroutine=get_paragraph,
            name="get_paragraph",
            description="Get an exact Guidelines paragraph by para_ref.",
        ),
    ]
    if context.roles.intersection({"reviewer", "auditor"}):
        tools.append(
            StructuredTool.from_function(
                coroutine=search_inventory,
                name="search_inventory",
                description="Search inventory records for the current tenant.",
            )
        )
    return tools
