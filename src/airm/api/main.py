from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager
from typing import TYPE_CHECKING, Annotated
from uuid import UUID, uuid4

import structlog
from fastapi import Depends, FastAPI, HTTPException
from fastapi.responses import StreamingResponse
from langgraph.types import Command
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


class ReviewDecisionRequest(BaseModel):
    decision: str
    reason: str | None = None
    new_tier: str | None = None


def create_app(settings: Settings | None = None, checkpointer: object | None = None) -> FastAPI:
    app_settings = settings or get_settings()
    configure_logging(app_settings.log_level)
    application = FastAPI(title="AIRM Copilot", lifespan=lifespan)
    application.state.settings = app_settings
    application.state.assessments = {}
    application.state.assessment_tasks = {}
    application.state.review_tasks = {}
    application.state.inventory_records = {}
    application.state.audit_events = {}
    application.state.assessment_graph = create_assessment_graph(checkpointer=checkpointer)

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
                if result.get("review_task_id") is not None:
                    review_task_id = result["review_task_id"]
                    packet = result["review_packet"]
                    application.state.review_tasks[(user.tenant_id, review_task_id)] = {
                        "review_task_id": str(review_task_id),
                        "assessment_id": str(assessment_id),
                        "use_case_id": str(use_case_id),
                        "status": "pending",
                        "packet": packet.model_dump(mode="json"),
                    }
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

    @application.get("/reviews", tags=["reviews"])
    async def review_queue(
        user: Annotated[AuthenticatedUser, Depends(require_roles("reviewer"))],
        status: str = "pending",
    ) -> list[dict[str, object]]:
        return [
            task
            for (tenant_id, _review_task_id), task in application.state.review_tasks.items()
            if tenant_id == user.tenant_id and task["status"] == status
        ]

    @application.get("/reviews/{review_task_id}", tags=["reviews"])
    async def get_review(
        review_task_id: UUID,
        user: Annotated[AuthenticatedUser, Depends(require_roles("reviewer"))],
    ) -> dict[str, object]:
        task = application.state.review_tasks.get((user.tenant_id, review_task_id))
        if task is None:
            raise HTTPException(status_code=404, detail="Review task not found")
        return dict(task)

    @application.post("/reviews/{review_task_id}/decision", tags=["reviews"])
    async def decide_review(
        review_task_id: UUID,
        request: ReviewDecisionRequest,
        user: Annotated[AuthenticatedUser, Depends(require_roles("reviewer"))],
    ) -> dict[str, object]:
        task = application.state.review_tasks.get((user.tenant_id, review_task_id))
        if task is None:
            raise HTTPException(status_code=404, detail="Review task not found")
        if request.decision not in {"approve", "override", "request_info", "reject"}:
            raise HTTPException(status_code=422, detail="Invalid review decision")
        if request.decision == "override" and (
            request.reason is None
            or not request.reason.strip()
            or request.new_tier not in {"LOW", "MEDIUM", "HIGH"}
        ):
            raise HTTPException(
                status_code=422,
                detail="Override requires a reason and new tier",
            )

        assessment_id = UUID(str(task["assessment_id"]))
        assessment = application.state.assessments.get((user.tenant_id, assessment_id), {})
        payload = assessment.get("payload", {})
        if request.decision == "approve" and payload.get("owner") == user.subject:
            raise HTTPException(
                status_code=403, detail="Reviewer cannot approve their own use case"
            )

        decision_payload = {
            "decision": request.decision,
            "reviewer_subject": user.subject,
            "reason": request.reason,
            "new_tier": request.new_tier,
        }
        result = await application.state.assessment_graph.ainvoke(
            Command(resume=decision_payload),
            config={"configurable": {"thread_id": str(assessment_id)}},
        )
        application.state.assessments[(user.tenant_id, assessment_id)] = result
        task["status"] = "decided"
        task["decision"] = decision_payload

        audit_key = (user.tenant_id, uuid4())
        application.state.audit_events[audit_key] = {
            "actor_subject": user.subject,
            "action": "review.decided",
            "resource_type": "review_task",
            "resource_id": str(review_task_id),
            "metadata": decision_payload,
        }

        if request.decision in {"approve", "override"}:
            current = [
                record
                for (tenant_id, _use_case_id), record in application.state.inventory_records.items()
                if tenant_id == user.tenant_id and record["use_case_id"] == task["use_case_id"]
            ]
            version = len(current) + 1
            inventory_id = uuid4()
            residual = result.get("residual_tier") or result.get("inherent_tier")
            if request.decision == "override" and request.new_tier is not None:
                residual = request.new_tier
            record = {
                "inventory_id": str(inventory_id),
                "use_case_id": str(task["use_case_id"]),
                "assessment_id": str(assessment_id),
                "version": version,
                "name": payload.get("name"),
                "purpose_and_description": payload.get("business_purpose"),
                "approved_scope_of_use": payload.get("jurisdictions", []),
                "model_type": payload.get("system_type", "unknown"),
                "data_used": payload.get("data_used", []),
                "dependencies": payload.get("dependencies", []),
                "third_party": payload.get("third_party_providers", []),
                "agent_attributes": payload.get("agent_attributes", {}),
                "lifecycle_status": payload.get("lifecycle_status", "proposed"),
                "materiality": {
                    "inherent": result.get("inherent_tier"),
                    "residual": residual,
                    "methodology_version": result.get("methodology_version"),
                },
                "review_status": "overridden" if request.decision == "override" else "approved",
                "corpus_id": str(result.get("corpus_id", task["packet"]["corpus_id"])),
            }
            application.state.inventory_records[(user.tenant_id, task["use_case_id"])] = record

        return {"review_task_id": str(review_task_id), "decision": request.decision}

    @application.get("/inventory", tags=["inventory"])
    async def list_inventory(
        user: Annotated[AuthenticatedUser, Depends(require_roles("reviewer", "auditor"))],
    ) -> list[dict[str, object]]:
        return [
            record
            for (tenant_id, _use_case_id), record in application.state.inventory_records.items()
            if tenant_id == user.tenant_id
        ]

    @application.get("/inventory/{inventory_id}/history", tags=["inventory"])
    async def inventory_history(
        inventory_id: UUID,
        user: Annotated[AuthenticatedUser, Depends(require_roles("reviewer", "auditor"))],
    ) -> list[dict[str, object]]:
        for (tenant_id, _use_case_id), record in application.state.inventory_records.items():
            if tenant_id == user.tenant_id and record["inventory_id"] == str(inventory_id):
                return [record]
        raise HTTPException(status_code=404, detail="Inventory record not found")

    @application.get(
        "/assessments/{assessment_id}/report",
        tags=["assessments"],
        response_model=None,
    )
    async def assessment_report(
        assessment_id: UUID,
        user: Annotated[AuthenticatedUser, Depends(ASSESSMENT_ROLES)],
        format: str = "json",
    ) -> dict[str, object] | StreamingResponse:
        state = application.state.assessments.get((user.tenant_id, assessment_id))
        if state is None:
            raise HTTPException(status_code=404, detail="Assessment not found")
        report = {
            "assessment_id": str(assessment_id),
            "identification": (
                state["identification"].model_dump(mode="json")
                if state.get("identification") is not None
                else None
            ),
            "routing": (
                state["routing"].model_dump(mode="json")
                if state.get("routing") is not None
                else None
            ),
            "dimension_scores": [
                score.model_dump(mode="json") for score in state.get("dimension_scores", [])
            ],
            "inherent_tier": state.get("inherent_tier"),
            "residual_tier": state.get("residual_tier"),
            "deployment_readiness": state.get("deployment_readiness"),
            "controls": [control.model_dump(mode="json") for control in state.get("controls", [])],
            "gap_findings": [
                finding.model_dump(mode="json") for finding in state.get("gap_findings", [])
            ],
            "unverified_items": [
                failure.model_dump(mode="json")
                for failure in state.get("verification_failures", [])
            ],
            "methodology_version": state.get("methodology_version"),
            "corpus_id": str(state["corpus_id"]),
            "disclaimer": (
                "Decision support only; not a replacement for the designated control "
                "function or legal advice."
            ),
            "timeline": {
                "ai_oversight_materiality_effective": "2027-10-07",
                "lifecycle_controls_effective": "2028-10-07",
            },
        }
        if format == "md":
            markdown = "# AI Risk Assessment Report\n\n"
            markdown += f"- Assessment: `{assessment_id}`\n"
            markdown += f"- Inherent tier: {report['inherent_tier']}\n"
            markdown += f"- Residual tier: {report['residual_tier']}\n"
            markdown += f"- Deployment readiness: {report['deployment_readiness']}\n\n"
            markdown += "## Citations\n\n"
            for control in state.get("controls", []):
                markdown += (
                    f"- `{control.area}`: "
                    + ", ".join(f"`{reference}`" for reference in control.para_refs)
                    + "\n"
                )
            markdown += "\n## Disclaimer\n\n" + str(report["disclaimer"]) + "\n"
            return StreamingResponse(
                iter([markdown]),
                media_type="text/markdown",
            )
        if format not in {"json", "md"}:
            raise HTTPException(status_code=422, detail="format must be json or md")
        return report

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
