from __future__ import annotations

from collections.abc import Awaitable, Callable
from uuid import UUID

from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from airm.core.observability import QUEUE_AGE_SECONDS, QUEUE_DEPTH, manual_span, tenant_hash
from airm.db.models import Job

JobHandler = Callable[[dict[str, object]], Awaitable[None]]


async def claim_next_job(session: AsyncSession, tenant_id: UUID) -> Job | None:
    await session.execute(
        text("SELECT set_config('app.tenant_id', :tenant_id, true)"),
        {"tenant_id": str(tenant_id)},
    )
    statement = (
        select(Job)
        .where(Job.tenant_id == tenant_id)
        .where(Job.status.in_(["queued", "retry"]))
        .order_by(Job.run_at)
        .with_for_update(skip_locked=True)
        .limit(1)
    )
    job = (await session.execute(statement)).scalar_one_or_none()
    if job is not None:
        job.status = "processing"
        job.started_at = job.run_at
        await session.flush()
    return job


async def process_job(
    session: AsyncSession,
    tenant_id: UUID,
    handler: JobHandler,
) -> Job | None:
    job = await claim_next_job(session, tenant_id)
    if job is None:
        QUEUE_DEPTH.observe(0)
        return None
    QUEUE_DEPTH.observe(1)
    QUEUE_AGE_SECONDS.observe(0)
    try:
        with manual_span(
            "worker.process_job",
            tenant_hash=tenant_hash(tenant_id),
            job_id=str(job.id),
        ):
            await handler(job.payload)
        job.status = "ready"
        job.finished_at = job.run_at
        job.error = None
    except Exception as exc:
        job.attempts += 1
        if job.attempts >= job.max_attempts:
            job.status = "failed"
            job.finished_at = job.run_at
        else:
            job.status = "retry"
        job.error = str(exc)
    await session.flush()
    return job
