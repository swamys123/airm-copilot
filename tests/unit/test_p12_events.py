from __future__ import annotations

from datetime import UTC, datetime
from typing import cast
from uuid import uuid4

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from airm.db.models import OutboxEvent
from airm.events.outbox import (
    EventEnvelope,
    mark_failed,
    replay_dlq_event,
    serialize_envelope,
)


class _FlushSession:
    async def flush(self) -> None:
        return None


class _ReplaySession(_FlushSession):
    def __init__(self, event: OutboxEvent) -> None:
        self.event = event

    async def get(self, _model: object, _event_id: object) -> OutboxEvent:
        return self.event


def test_event_envelope_round_trip_preserves_tenant_and_payload() -> None:
    envelope = EventEnvelope(
        event_id=uuid4(),
        tenant_id=uuid4(),
        event_type="assessment.completed",
        occurred_at=datetime.now(UTC),
        payload={"assessment_id": str(uuid4())},
    )

    restored = EventEnvelope.model_validate_json(serialize_envelope(envelope))

    assert restored == envelope


@pytest.mark.asyncio
async def test_failed_outbox_moves_to_dlq_after_max_attempts() -> None:
    event = OutboxEvent(
        id=uuid4(),
        tenant_id=uuid4(),
        topic="airm.events",
        event_type="review.decided",
        payload={"decision": "approve"},
        status="publishing",
        attempts=3,
        max_attempts=3,
    )
    session = cast(AsyncSession, _FlushSession())

    await mark_failed(session, event, error="broker unavailable")

    assert event.status == "dlq"
    assert event.last_error == "broker unavailable"


@pytest.mark.asyncio
async def test_dlq_event_can_be_replayed() -> None:
    event = OutboxEvent(
        id=uuid4(),
        tenant_id=uuid4(),
        topic="airm.events",
        event_type="inventory.updated",
        payload={"version": 1},
        status="dlq",
        attempts=3,
        max_attempts=3,
        last_error="broker unavailable",
    )
    session = cast(AsyncSession, _ReplaySession(event))

    replayed = await replay_dlq_event(session, event.id)

    assert replayed.status == "pending"
    assert replayed.attempts == 0
    assert replayed.last_error is None
