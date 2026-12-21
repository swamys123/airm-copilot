from __future__ import annotations

import json
from datetime import UTC, datetime
from typing import Literal, cast
from uuid import UUID

from aiokafka import AIOKafkaProducer  # type: ignore[import-untyped]
from pydantic import BaseModel, Field
from sqlalchemy import select, text
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from airm.db.models import EventReadModel, OutboxEvent

EventType = Literal["assessment.completed", "review.decided", "inventory.updated"]
EventStatus = Literal["pending", "publishing", "published", "dlq"]


class EventEnvelope(BaseModel):
    event_id: UUID
    tenant_id: UUID
    event_type: EventType
    occurred_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    payload: dict[str, object]


def serialize_envelope(envelope: EventEnvelope) -> bytes:
    return json.dumps(envelope.model_dump(mode="json"), sort_keys=True).encode()


async def enqueue_event(
    session: AsyncSession,
    *,
    envelope: EventEnvelope,
) -> OutboxEvent:
    event = OutboxEvent(
        id=envelope.event_id,
        tenant_id=envelope.tenant_id,
        topic="airm.events",
        event_type=envelope.event_type,
        payload=envelope.payload,
        status="pending",
        attempts=0,
        max_attempts=3,
    )
    session.add(event)
    await session.flush()
    return event


async def claim_pending_events(
    session: AsyncSession,
    *,
    limit: int = 50,
) -> list[OutboxEvent]:
    stmt = (
        select(OutboxEvent)
        .where(
            OutboxEvent.status.in_(("pending", "publishing")),
            OutboxEvent.attempts < OutboxEvent.max_attempts,
        )
        .order_by(OutboxEvent.created_at)
        .limit(limit)
        .with_for_update(skip_locked=True)
    )
    result = await session.scalars(stmt)
    events = list(result)
    for event in events:
        event.status = "publishing"
        event.attempts += 1
    await session.flush()
    return events


async def mark_published(session: AsyncSession, event: OutboxEvent) -> None:
    event.status = "published"
    event.published_at = datetime.now(UTC)
    event.last_error = None
    await session.flush()


async def mark_failed(
    session: AsyncSession,
    event: OutboxEvent,
    *,
    error: str,
) -> None:
    event.last_error = error[:2000]
    event.status = "dlq" if event.attempts >= event.max_attempts else "pending"
    await session.flush()


async def replay_dlq_event(session: AsyncSession, event_id: UUID) -> OutboxEvent:
    event = await session.get(OutboxEvent, event_id)
    if event is None:
        raise KeyError(f"Outbox event {event_id} not found")
    if event.status != "dlq":
        raise ValueError("Only DLQ events can be replayed")
    event.status = "pending"
    event.attempts = 0
    event.last_error = None
    await session.flush()
    return event


async def publish_claimed_events(
    session: AsyncSession,
    *,
    bootstrap_servers: str,
) -> int:
    events = await claim_pending_events(session)
    if not events:
        await session.commit()
        return 0

    producer = AIOKafkaProducer(bootstrap_servers=bootstrap_servers)
    await producer.start()
    published = 0
    try:
        for event in events:
            envelope = EventEnvelope(
                event_id=event.id,
                tenant_id=event.tenant_id,
                event_type=cast(EventType, event.event_type),
                occurred_at=event.created_at,
                payload=event.payload,
            )
            try:
                await producer.send_and_wait(event.topic, serialize_envelope(envelope))
            except Exception as exc:
                await mark_failed(session, event, error=f"{type(exc).__name__}: {exc}")
            else:
                await mark_published(session, event)
                published += 1
        await session.commit()
    finally:
        await producer.stop()
    return published


async def apply_event_read_model(
    session: AsyncSession,
    *,
    envelope: EventEnvelope,
) -> EventReadModel:
    await session.execute(
        text("SELECT set_config('app.tenant_id', :tenant_id, true)"),
        {"tenant_id": str(envelope.tenant_id)},
    )
    stmt = (
        insert(EventReadModel)
        .values(
            tenant_id=envelope.tenant_id,
            event_id=envelope.event_id,
            event_type=envelope.event_type,
            payload=envelope.payload,
        )
        .on_conflict_do_nothing(
            constraint="uq_event_read_model_tenant_event",
        )
        .returning(EventReadModel)
    )
    result = await session.execute(stmt)
    read_model = result.scalar_one_or_none()
    if read_model is None:
        read_model = await session.scalar(
            select(EventReadModel).where(
                EventReadModel.tenant_id == envelope.tenant_id,
                EventReadModel.event_id == envelope.event_id,
            )
        )
    if read_model is None:
        raise RuntimeError("Event read-model insertion did not return a record")
    return read_model
