from __future__ import annotations

import os
from collections.abc import Iterator
from uuid import uuid4

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine
from testcontainers.community.postgres import PostgresContainer

from airm.core.config import get_settings
from airm.db.session import create_session_factory, tenant_session


@pytest.fixture
def postgres_engine() -> Iterator[AsyncEngine]:
    postgres = PostgresContainer(
        "pgvector/pgvector:pg16",
        username="airm",
        password="airm",
        dbname="airm",
    )
    with postgres:
        host = postgres.get_container_host_ip()
        port = postgres.get_exposed_port(5432)
        migration_url = f"postgresql+asyncpg://airm:airm@{host}:{port}/airm"
        os.environ["DATABASE_URL"] = migration_url
        get_settings.cache_clear()

        alembic_config = Config("alembic.ini")
        command.upgrade(alembic_config, "head")

        sync_url = migration_url.replace("postgresql+asyncpg://", "postgresql+psycopg://")
        setup_engine = create_engine(sync_url)
        with setup_engine.begin() as connection:
            connection.execute(
                text(
                    """
                    CREATE ROLE rls_test LOGIN PASSWORD 'rls-test' INHERIT
                    """
                )
            )
            connection.execute(text("GRANT airm_app TO rls_test"))
        setup_engine.dispose()

        yield create_async_engine(migration_url)


async def test_phase1_tenant_isolation_and_append_only_audit(
    postgres_engine: AsyncEngine,
) -> None:
    tenant_a = uuid4()
    tenant_b = uuid4()
    use_case_a = uuid4()
    use_case_b = uuid4()

    async with postgres_engine.begin() as connection:
        await connection.execute(
            text(
                """
                INSERT INTO tenants (id, name, slug, kill_switch_enabled, created_at, updated_at)
                VALUES (:tenant_a, 'Tenant A', 'tenant-a', false, now(), now()),
                       (:tenant_b, 'Tenant B', 'tenant-b', false, now(), now())
                """
            ),
            {"tenant_a": tenant_a, "tenant_b": tenant_b},
        )
        await connection.execute(
            text(
                """
                INSERT INTO use_cases
                    (id, tenant_id, name, lifecycle_status, created_at, updated_at)
                VALUES
                    (:use_case_a, :tenant_a, 'A Use Case', 'proposed', now(), now()),
                    (:use_case_b, :tenant_b, 'B Use Case', 'proposed', now(), now())
                """
            ),
            {
                "use_case_a": use_case_a,
                "use_case_b": use_case_b,
                "tenant_a": tenant_a,
                "tenant_b": tenant_b,
            },
        )

    host = postgres_engine.url.host
    port = postgres_engine.url.port
    app_url = f"postgresql+asyncpg://rls_test:rls-test@{host}:{port}/airm"
    app_engine = create_async_engine(app_url)
    app_factory = create_session_factory(app_engine)

    try:
        async with tenant_session(app_factory, tenant_a) as session:
            rows = (await session.execute(text("SELECT id, tenant_id FROM use_cases"))).all()
            assert [row.id for row in rows] == [use_case_a]

            audit_id = uuid4()
            await session.execute(
                text(
                    """
                    INSERT INTO audit_events
                        (id, tenant_id, actor_subject, action, resource_type,
                         resource_id, metadata, created_at)
                    VALUES
                        (:id, :tenant_id, 'test-user', 'create', 'use_case',
                         :resource_id, '{}'::jsonb, now())
                    """
                ),
                {
                    "id": audit_id,
                    "tenant_id": tenant_a,
                    "resource_id": str(use_case_a),
                },
            )

            with pytest.raises(DBAPIError):
                await session.execute(
                    text("UPDATE audit_events SET action = 'changed' WHERE id = :id"),
                    {"id": audit_id},
                )

            with pytest.raises(DBAPIError):
                await session.execute(
                    text("DELETE FROM audit_events WHERE id = :id"),
                    {"id": audit_id},
                )
    finally:
        await app_engine.dispose()
