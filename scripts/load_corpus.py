from __future__ import annotations

import argparse
import asyncio
import json
from collections.abc import Iterator
from dataclasses import replace
from pathlib import Path

from airm.core.config import get_settings
from airm.corpus.chunker import chunk_paragraphs
from airm.corpus.embeddings import FakeEmbeddingProvider, GeminiEmbeddingProvider
from airm.corpus.parser import parse_corpus_pdf
from airm.corpus.store import upsert_chunks, upsert_corpus
from airm.db.session import create_async_engine, create_session_factory


def batches[T](items: list[T], batch_size: int) -> Iterator[list[T]]:
    for start in range(0, len(items), batch_size):
        yield items[start : start + batch_size]


async def load_corpus(pdf_path: Path, manifest_path: Path, batch_size: int = 32) -> int:
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    paragraphs = parse_corpus_pdf(pdf_path)
    chunks = chunk_paragraphs(paragraphs)

    settings = get_settings()
    if settings.embedding_provider == "gemini":
        provider = GeminiEmbeddingProvider(
            api_key=settings.gemini_api_key.get_secret_value(),
            model=settings.gemini_embedding_model,
            dimension=settings.embedding_dim,
        )
    else:
        provider = FakeEmbeddingProvider(settings.embedding_dim)
    embedded_chunks = []
    chunk_batches = list(batches(chunks, batch_size))
    for batch_index, chunk_batch in enumerate(chunk_batches):
        texts = [chunk.full_text for chunk in chunk_batch]
        embeddings = provider.embed(texts)
        embedded_chunks.extend(
            replace(chunk, embedding=embedding)
            for chunk, embedding in zip(chunk_batch, embeddings, strict=True)
        )
        if batch_index < len(chunk_batches) - 1:
            await asyncio.sleep(65)

    engine = create_async_engine(settings.database_url)
    factory = create_session_factory(engine)
    try:
        async with factory() as session:
            async with session.begin():
                corpus = await upsert_corpus(
                    session,
                    document_name=manifest["document_name"],
                    version=manifest["version"],
                    source_url=manifest["source_url"],
                    sha256=manifest["sha256"],
                )
                await upsert_chunks(session, corpus_id=corpus.id, chunks=embedded_chunks)
    finally:
        await engine.dispose()
    return len(embedded_chunks)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Parse, embed, and load the MAS corpus.")
    parser.add_argument(
        "--pdf",
        type=Path,
        default=Path("data/corpus/Guidelines on Artificial Intelligence Risk Management.pdf"),
    )
    parser.add_argument(
        "--manifest",
        type=Path,
        default=Path("data/corpus/manifest.json"),
    )
    parser.add_argument("--batch-size", type=int, default=32)
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    count = asyncio.run(load_corpus(args.pdf, args.manifest, args.batch_size))
    print(f"Loaded {count} corpus chunks")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
