from __future__ import annotations

import asyncio
import os

from airm.core.config import Settings
from airm.db.session import create_async_engine, create_session_factory
from airm.events.outbox import publish_claimed_events


async def main() -> None:
    settings = Settings()
    engine = create_async_engine(settings.database_url)
    factory = create_session_factory(engine)
    bootstrap_servers = os.getenv("KAFKA_BOOTSTRAP_SERVERS", "redpanda:9092")
    try:
        while True:
            async with factory() as session:
                await publish_claimed_events(
                    session,
                    bootstrap_servers=bootstrap_servers,
                )
            await asyncio.sleep(5)
    finally:
        await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())
