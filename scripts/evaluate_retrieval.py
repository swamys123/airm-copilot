from __future__ import annotations

import argparse
import asyncio
import json
import math
from datetime import UTC, datetime
from pathlib import Path
from typing import TypedDict
from uuid import UUID

import yaml
from sqlalchemy import select

from airm.core.config import get_settings
from airm.corpus.embeddings import (
    EmbeddingProvider,
    FakeEmbeddingProvider,
    GeminiEmbeddingProvider,
)
from airm.corpus.hybrid import hybrid_search
from airm.db.models import Corpus
from airm.db.session import create_async_engine, create_session_factory


class QueryCase(TypedDict):
    query: str
    expected: str


class RetrievalMetrics(TypedDict):
    recall_at_5: float
    mrr: float
    ndcg: float
    query_count: int
    failures: list[str]


def _rank_matches(ranked: list[dict[str, object]], expected: str) -> int | None:
    for index, row in enumerate(ranked, start=1):
        if row["para_ref"] == expected or row["parent_ref"] == expected:
            return index
    return None


def calculate_metrics(results: list[tuple[str, str, int | None]]) -> RetrievalMetrics:
    failures = [
        f"{query} -> expected {expected}, rank={rank}"
        for query, expected, rank in results
        if rank is None or rank > 5
    ]
    ranks = [rank for _query, _expected, rank in results]
    recall_hits = sum(rank is not None and rank <= 5 for rank in ranks)
    reciprocal_ranks = [1.0 / rank if rank is not None else 0.0 for rank in ranks]
    ndcgs = [
        1.0 / math.log2(rank + 1) if rank is not None else 0.0
        for rank in ranks
    ]
    return {
        "recall_at_5": recall_hits / len(results) if results else 0.0,
        "mrr": sum(reciprocal_ranks) / len(results) if results else 0.0,
        "ndcg": sum(ndcgs) / len(results) if results else 0.0,
        "query_count": len(results),
        "failures": failures,
    }


async def evaluate_live(
    *,
    eval_path: Path,
    report_dir: Path,
    manifest_path: Path = Path("data/corpus/manifest.json"),
) -> RetrievalMetrics:
    settings = get_settings()
    provider: EmbeddingProvider
    if settings.embedding_provider == "gemini":
        provider = GeminiEmbeddingProvider(
            api_key=settings.gemini_api_key.get_secret_value(),
            model=settings.gemini_embedding_model,
            dimension=settings.embedding_dim,
        )
    else:
        provider = FakeEmbeddingProvider(settings.embedding_dim)

    raw_cases = yaml.safe_load(eval_path.read_text(encoding="utf-8"))
    cases = [QueryCase(query=item["query"], expected=item["expected"]) for item in raw_cases]
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))

    engine = create_async_engine(settings.database_url)
    factory = create_session_factory(engine)
    results: list[tuple[str, str, int | None]] = []
    try:
        async with factory() as session:
            corpus = await session.scalar(
                select(Corpus).where(Corpus.sha256 == manifest["sha256"])
            )
            if corpus is None:
                raise RuntimeError("No active corpus is loaded")
            corpus_id: UUID = corpus.id
            for case in cases:
                query_embedding = provider.embed([case["query"]])[0]
                ranked = await hybrid_search(
                    session,
                    corpus_id=corpus_id,
                    query=case["query"],
                    query_embedding=query_embedding,
                    candidates=20,
                    k=5,
                )
                rank = _rank_matches(ranked, case["expected"])
                results.append((case["query"], case["expected"], rank))
    finally:
        await engine.dispose()

    metrics = calculate_metrics(results)
    report_dir.mkdir(parents=True, exist_ok=True)
    timestamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    report_path = report_dir / f"retrieval_{timestamp}.json"
    report = {
        "date": datetime.now(UTC).isoformat(),
        "provider": settings.embedding_provider,
        "model": settings.gemini_embedding_model if settings.embedding_provider == "gemini" else "fake",
        "dimension": settings.embedding_dim,
        "threshold_recall_at_5": 0.9,
        **metrics,
    }
    report_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2))
    return metrics


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Evaluate live corpus retrieval.")
    parser.add_argument(
        "--eval",
        dest="eval_path",
        type=Path,
        default=Path("eval/golden/retrieval_queries.yaml"),
    )
    parser.add_argument(
        "--reports",
        dest="report_dir",
        type=Path,
        default=Path("eval/reports"),
    )
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    metrics = asyncio.run(
        evaluate_live(eval_path=args.eval_path, report_dir=args.report_dir)
    )
    if metrics["recall_at_5"] < 0.9:
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
