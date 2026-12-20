from __future__ import annotations

from contextlib import asynccontextmanager
from typing import TYPE_CHECKING

import structlog
from fastapi import FastAPI, HTTPException
from sqlalchemy import select

from airm.core.config import Settings, get_settings
from airm.core.logging import configure_logging
from airm.db.models import Corpus, GuidelineChunk
from airm.db.session import create_async_engine

if TYPE_CHECKING:
    from collections.abc import AsyncIterator


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    logger = structlog.get_logger(__name__)
    logger.info("application_started")
    yield
    logger.info("application_stopped")


def create_app(settings: Settings | None = None) -> FastAPI:
    app_settings = settings or get_settings()
    configure_logging(app_settings.log_level)
    application = FastAPI(title="AIRM Copilot", lifespan=lifespan)
    application.state.settings = app_settings

    @application.get("/health", tags=["health"])
    async def health() -> dict[str, str]:
        return {"status": "ok"}

    @application.get("/corpus/paragraphs/{para_ref}", tags=["corpus"])
    async def corpus_paragraph(para_ref: str) -> dict[str, object]:
        engine = create_async_engine(app_settings.database_url)
        try:
            async with engine.connect() as connection:
                result = await connection.execute(
                    select(GuidelineChunk)
                    .join(Corpus, GuidelineChunk.corpus_id == Corpus.id)
                    .where(Corpus.is_active.is_(True))
                    .where(GuidelineChunk.para_ref == para_ref)
                )
                chunk = result.scalar_one_or_none()
        finally:
            await engine.dispose()

        if chunk is None:
            raise HTTPException(status_code=404, detail="Paragraph not found")
        return {
            "corpus_id": str(chunk.corpus_id),
            "section": chunk.section,
            "para_ref": chunk.para_ref,
            "parent_ref": chunk.parent_ref,
            "kind": chunk.kind,
            "text": chunk.full_text,
            "page": chunk.page,
        }

    return application


app = create_app()
