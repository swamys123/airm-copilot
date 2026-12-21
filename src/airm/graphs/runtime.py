from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any

from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver
from psycopg import AsyncConnection
from psycopg.rows import dict_row


@asynccontextmanager
async def assessment_checkpointer(checkpoint_db_url: str) -> AsyncIterator[Any]:
    connection = await AsyncConnection.connect(
        checkpoint_db_url,
        autocommit=True,
        row_factory=dict_row,
    )
    try:
        checkpointer = AsyncPostgresSaver(connection)
        await checkpointer.setup()
        yield checkpointer
    finally:
        await connection.close()
