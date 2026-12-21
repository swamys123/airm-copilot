from __future__ import annotations

import asyncio
import os
from typing import Any

from aiokafka import AIOKafkaConsumer  # type: ignore[import-untyped]

from airm.core.config import Settings
from airm.db.session import create_async_engine, create_session_factory
from airm.events.outbox import EventEnvelope, apply_event_read_model


async def main() -> None:
    settings = Settings()
    engine = create_async_engine(settings.database_url)
    factory = create_session_factory(engine)
    bootstrap_servers = os.getenv("KAFKA_BOOTSTRAP_SERVERS", "redpanda:9092")
    consumer = AIOKafkaConsumer(
        "airm.events",
        bootstrap_servers=bootstrap_servers,
        group_id="airm-event-read-model",
        enable_auto_commit=True,
        auto_offset_reset="earliest",
    )
    await consumer.start()
    try:
        async for message in consumer:
            payload: Any = message.value
            envelope = EventEnvelope.model_validate_json(payload)
            async with factory() as session:
                await apply_event_read_model(session, envelope=envelope)
                await session.commit()
    finally:
        await consumer.stop()
        await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())
