from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager
from typing import TYPE_CHECKING, Annotated
from uuid import UUID, uuid4

import structlog
from fastapi import Depends, FastAPI, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
from sqlalchemy import select

from airm.core.config import Settings, get_settings
from airm.core.logging import configure_logging
from airm.core.security import AuthenticatedUser, require_roles
from airm.db.models import Corpus, GuidelineChunk
from airm.db.session import create_async_engine
from airm.graphs.assessment import create_assessment_graph
from airm.graphs.state import AssessmentState
from airm.usecases import UseCaseCreate

if TYPE_CHECKING:
    from collections.abc import AsyncIterator


ASSESSMENT_ROLES = require_roles("submitter", "reviewer", "auditor")


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    logger = structlog.get_logger(__name__)
    logger.info("application_started")
    yield
    logger.info("application_stopped")


class AssessmentStartRequest(BaseModel):
    payload: UseCaseCreate


class AssessmentStartResponse(BaseModel):
    assessment_id: UUID
    status: str


def create_app(settings: Settings | None = None) -> FastAPI:
    app_settings = settings or get_settings()
    configure_logging(app_settings.log_level)
    application = FastAPI(title="AIRM Copilot", lifespan=lifespan)
    application.state.settings = app_settings
    application.state.assessments = {}
    application.state.assessment_tasks = {}
    application.state.assessment_graph = create_assessment_graph()

    @application.get("/health", tags=["health"])
    async def health() -> dict[str, str]:
        return {"status": "ok"}

    @application.post(
        "/use-cases/{use_case_id}/assessments",
        response_model=AssessmentStartResponse,
        tags=["assessments"],
    )
    async def start_assessment(
        use_case_id: UUID,
        request: AssessmentStartRequest,
        user: Annotated[AuthenticatedUser, Depends(ASSESSMENT_ROLES)],
    ) -> AssessmentStartResponse:
        assessment_id = uuid4()
        state: AssessmentState = {
            "assessment_id": assessment_id,
            "tenant_id": user.tenant_id,
            "use_case_id": use_case_id,
            "corpus_id": uuid4(),
            "payload": request.payload.model_dump(mode="json"),
            "status": "started",
            "retry_count": 0,
        }
        application.state.assessments[(user.tenant_id, assessment_id)] = state

        async def run_assessment() -> None:
            try:
                result = await application.state.assessment_graph.ainvoke(
                    state,
                    config={"configurable": {"thread_id": str(assessment_id)}},
                )
                application.state.assessments[(user.tenant_id, assessment_id)] = result
            except Exception as exc:
                failed = dict(state)
                failed["status"] = "failed"
                failed["error"] = str(exc)
                application.state.assessments[(user.tenant_id, assessment_id)] = failed

        task = asyncio.create_task(run_assessment())
        application.state.assessment_tasks[assessment_id] = task
        return AssessmentStartResponse(assessment_id=assessment_id, status="started")

    @application.get(
        "/assessments/{assessment_id}",
        tags=["assessments"],
    )
    async def get_assessment(
        assessment_id: UUID,
        user: Annotated[AuthenticatedUser, Depends(ASSESSMENT_ROLES)],
    ) -> dict[str, object]:
        state = application.state.assessments.get((user.tenant_id, assessment_id))
        if state is None:
            raise HTTPException(status_code=404, detail="Assessment not found")
        return {
            key: value.model_dump(mode="json") if hasattr(value, "model_dump") else value
            for key, value in state.items()
        }

    @application.get(
        "/assessments/{assessment_id}/events",
        tags=["assessments"],
    )
    async def assessment_events(
        assessment_id: UUID,
        user: Annotated[AuthenticatedUser, Depends(ASSESSMENT_ROLES)],
    ) -> StreamingResponse:
        if (user.tenant_id, assessment_id) not in application.state.assessments:
            raise HTTPException(status_code=404, detail="Assessment not found")

        async def stream() -> AsyncIterator[str]:
            last_status: str | None = None
            for _ in range(100):
                state = application.state.assessments.get((user.tenant_id, assessment_id))
                if state is None:
                    break
                status = str(state["status"])
                if status != last_status:
                    yield f"event: progress\ndata: {status}\n\n"
                    last_status = status
                if status in {"completed", "pending_review", "failed"}:
                    break
                await asyncio.sleep(0.01)

        return StreamingResponse(stream(), media_type="text/event-stream")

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
