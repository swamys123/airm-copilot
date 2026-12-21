from __future__ import annotations

import asyncio
from uuid import uuid4

import pytest
from aiokafka import (  # type: ignore[import-untyped]
    AIOKafkaConsumer,
    AIOKafkaProducer,
)
from testcontainers.core.container import DockerContainer

from airm.events.outbox import EventEnvelope, serialize_envelope


@pytest.mark.integration
@pytest.mark.asyncio
async def test_redpanda_event_round_trip() -> None:
    container = (
        DockerContainer("redpandadata/redpanda:v25.2.8")
        .with_bind_ports(9092, 19092)
        .with_command(
            [
                "redpanda",
                "start",
                "--mode",
                "dev-container",
                "--smp",
                "1",
                "--overprovisioned",
                "--kafka-addr",
                "0.0.0.0:9092",
                "--advertise-kafka-addr",
                "127.0.0.1:19092",
            ]
        )
    )
    with container:
        await asyncio.sleep(5)
        bootstrap_servers = "127.0.0.1:19092"
        producer = AIOKafkaProducer(bootstrap_servers=bootstrap_servers)
        consumer = AIOKafkaConsumer(
            "airm.events",
            bootstrap_servers=bootstrap_servers,
            group_id=f"test-{uuid4()}",
            auto_offset_reset="earliest",
        )
        await producer.start()
        await asyncio.sleep(2)
        await consumer.start()
        try:
            envelope = EventEnvelope(
                event_id=uuid4(),
                tenant_id=uuid4(),
                event_type="inventory.updated",
                payload={"version": 1},
            )
            await producer.send_and_wait("airm.events", serialize_envelope(envelope))
            message = await asyncio.wait_for(consumer.__anext__(), timeout=15)
            restored = EventEnvelope.model_validate_json(message.value)
            assert restored == envelope
        finally:
            await consumer.stop()
            await producer.stop()
