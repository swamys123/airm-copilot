from __future__ import annotations

from collections.abc import Sequence
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from airm.corpus.refs import extract_references, extract_topic_references


def rrf_fusion(
    vector_ids: Sequence[str],
    full_text_ids: Sequence[str],
    *,
    k: int = 60,
) -> list[tuple[str, float]]:
    scores: dict[str, float] = {}
    for rank, item_id in enumerate(vector_ids, start=1):
        scores[item_id] = scores.get(item_id, 0.0) + 1.0 / (k + rank)
    for rank, item_id in enumerate(full_text_ids, start=1):
        scores[item_id] = scores.get(item_id, 0.0) + 1.0 / (k + rank)
    return sorted(scores.items(), key=lambda item: (-item[1], item[0]))


def rrf_rank(
    vector_ids: Sequence[str],
    full_text_ids: Sequence[str],
    *,
    k: int = 60,
) -> list[str]:
    return [item_id for item_id, _score in rrf_fusion(vector_ids, full_text_ids, k=k)]


rrf_merge = rrf_fusion


HYBRID_SEARCH_SQL = text(
    """
    WITH q AS (
        SELECT websearch_to_tsquery('english', :qtext) AS tsq
    ),
    v AS (
        SELECT id, row_number() OVER (
            ORDER BY embedding <=> CAST(:qvec AS vector)
        ) AS r
        FROM guideline_chunks
        WHERE corpus_id = :corpus_id
          AND tenant_id IS NULL
          AND embedding IS NOT NULL
        ORDER BY embedding <=> CAST(:qvec AS vector)
        LIMIT :candidates
    ),
    f AS (
        SELECT c.id, row_number() OVER (
            ORDER BY ts_rank_cd(
                to_tsvector('english', coalesce(c.full_text, c.text)),
                q.tsq
            ) DESC
        ) AS r
        FROM guideline_chunks c, q
        WHERE c.corpus_id = :corpus_id
          AND c.tenant_id IS NULL
          AND to_tsvector('english', coalesce(c.full_text, c.text)) @@ q.tsq
        ORDER BY ts_rank_cd(
            to_tsvector('english', coalesce(c.full_text, c.text)),
            q.tsq
        ) DESC
        LIMIT :candidates
    ),
    g AS (
        SELECT id, row_number() OVER (
            ORDER BY similarity(coalesce(full_text, text), :qtext) DESC
        ) AS r
        FROM guideline_chunks
        WHERE corpus_id = :corpus_id
          AND tenant_id IS NULL
        ORDER BY similarity(coalesce(full_text, text), :qtext) DESC
        LIMIT :candidates
    )
    SELECT c.id, c.para_ref, c.parent_ref, c.section, c.kind, c.text,
           COALESCE(1.0 / (60 + v.r), 0)
           + COALESCE(1.0 / (60 + f.r), 0)
           + COALESCE(1.0 / (60 + g.r), 0) AS rrf
    FROM guideline_chunks c
    LEFT JOIN v ON v.id = c.id
    LEFT JOIN f ON f.id = c.id
    LEFT JOIN g ON g.id = c.id
    WHERE v.id IS NOT NULL OR f.id IS NOT NULL OR g.id IS NOT NULL
    ORDER BY rrf DESC
    LIMIT :k
    """
)


async def hybrid_search(
    session: AsyncSession,
    *,
    corpus_id: UUID,
    query: str,
    query_embedding: list[float],
    candidates: int = 20,
    k: int = 5,
) -> list[dict[str, object]]:
    result = await session.execute(
        HYBRID_SEARCH_SQL,
        {
            "qtext": query,
            "qvec": str(query_embedding),
            "corpus_id": corpus_id,
            "candidates": candidates,
            "k": k,
        },
    )
    rows = result.mappings().all()
    ranked = [dict(row) for row in rows]

    references = list(dict.fromkeys([*extract_references(query), *extract_topic_references(query)]))
    if not references:
        return ranked

    boosted: list[dict[str, object]] = []
    seen: set[str] = set()
    for reference in references:
        exact = await session.execute(
            text(
                """
                SELECT id, para_ref, parent_ref, section, kind, text,
                       1.0 AS rrf
                FROM guideline_chunks
                WHERE corpus_id = :corpus_id
                  AND tenant_id IS NULL
                  AND (para_ref = :reference OR parent_ref = :reference)
                ORDER BY para_ref
                """
            ),
            {"corpus_id": corpus_id, "reference": reference},
        )
        for row in exact.mappings():
            if row["para_ref"] not in seen:
                seen.add(row["para_ref"])
                boosted.append(dict(row))

    boosted.extend(row for row in ranked if row["para_ref"] not in seen)
    return boosted[:k]
