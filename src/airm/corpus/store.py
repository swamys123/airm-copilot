from __future__ import annotations

from typing import cast
from uuid import UUID

from sqlalchemy import update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from airm.corpus.chunker import CorpusChunk
from airm.db.models import Corpus, GuidelineChunk


async def upsert_corpus(
    session: AsyncSession,
    *,
    document_name: str,
    version: str,
    source_url: str,
    sha256: str,
) -> Corpus:
    await session.execute(
        update(Corpus)
        .where(Corpus.document_name == document_name)
        .where(Corpus.is_active.is_(True))
        .values(is_active=False)
    )

    insert_corpus = insert(Corpus).values(
        document_name=document_name,
        version=version,
        source_url=source_url,
        sha256=sha256,
        is_active=True,
    )
    corpus = await session.scalar(
        insert_corpus.on_conflict_do_update(
            index_elements=["document_name", "version"],
            set_={
                "source_url": source_url,
                "sha256": sha256,
                "is_active": True,
            },
        ).returning(Corpus)
    )
    if corpus is None:
        raise RuntimeError("Failed to upsert corpus")
    return cast(Corpus, corpus)


async def upsert_chunks(
    session: AsyncSession,
    *,
    corpus_id: UUID,
    chunks: list[CorpusChunk],
) -> int:
    values: list[dict[str, object]] = []
    for chunk in chunks:
        values.append(
            {
                "corpus_id": corpus_id,
                "tenant_id": None,
                "section": chunk.section,
                "para_ref": chunk.para_ref,
                "parent_ref": chunk.parent_ref,
                "kind": chunk.kind,
                "text": chunk.text,
                "full_text": chunk.full_text,
                "page": chunk.page,
                "embedding": chunk.embedding,
            }
        )
    if not values:
        return 0

    statement = insert(GuidelineChunk).values(values)
    statement = statement.on_conflict_do_update(
        constraint="uq_guideline_chunk_corpus_para",
        set_={
            "tenant_id": statement.excluded.tenant_id,
            "section": statement.excluded.section,
            "parent_ref": statement.excluded.parent_ref,
            "kind": statement.excluded.kind,
            "text": statement.excluded.text,
            "full_text": statement.excluded.full_text,
            "page": statement.excluded.page,
            "embedding": statement.excluded.embedding,
        },
    )
    await session.execute(statement)
    return len(values)
