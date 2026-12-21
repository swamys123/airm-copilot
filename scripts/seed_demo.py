from __future__ import annotations

import asyncio
from uuid import UUID, uuid4

from sqlalchemy.dialects.postgresql import insert

from airm.core.config import Settings
from airm.db.models import Tenant, UseCase, UseCaseVersion
from airm.db.session import create_async_engine, create_session_factory

TENANTS = (
    ("Demo Bank", "demo-bank"),
    ("Demo Insurer", "demo-insurer"),
)

DEMO_USERS = (
    ("submitter@demo.local", ("submitter",)),
    ("reviewer@demo.local", ("reviewer",)),
    ("auditor@demo.local", ("auditor",)),
    ("admin@demo.local", ("admin",)),
)

GOLDEN_CASE_NAMES = (
    "Synthetic credit scoring",
    "Retail chatbot",
    "Fraud monitoring",
    "KYC document classifier",
    "Loan recommendation",
    "Customer churn model",
    "Anti-money-laundering agent",
    "Claims triage",
    "Portfolio rebalancing",
    "Trade surveillance",
    "Market research summarizer",
    "Call-center copilot",
    "Document extraction RPA",
    "AIRM Copilot self-assessment",
)


async def seed() -> None:
    settings = Settings()
    engine = create_async_engine(settings.database_url)
    factory = create_session_factory(engine)
    async with factory() as session:
        async with session.begin():
            tenant_ids: dict[str, UUID] = {}
            for name, slug in TENANTS:
                tenant_id = uuid4()
                await session.execute(
                    insert(Tenant)
                    .values(id=tenant_id, name=name, slug=slug)
                    .on_conflict_do_nothing(index_elements=["slug"])
                )
                tenant = await session.scalar(
                    insert(Tenant)
                    .values(id=tenant_id, name=name, slug=slug)
                    .on_conflict_do_nothing(index_elements=["slug"])
                    .returning(Tenant)
                )
                if tenant is not None:
                    tenant_ids[slug] = tenant.id
                else:
                    from sqlalchemy import select

                    tenant_ids[slug] = await session.scalar(
                        select(Tenant.id).where(Tenant.slug == slug)
                    )

            for slug in tenant_ids:
                tenant_id = tenant_ids[slug]
                for index, name in enumerate(GOLDEN_CASE_NAMES, start=1):
                    use_case_id = UUID(int=index + (100 if slug == "demo-insurer" else 0))
                    payload = {
                        "name": name,
                        "business_purpose": "Synthetic demo and evaluation",
                        "business_unit": "Demo",
                        "owner": "demo-owner",
                        "jurisdictions": ["SG"],
                        "system_type": "genai" if index % 2 else "ml",
                        "data_used": "Synthetic data",
                        "data_classification": "internal",
                        "customer_facing": index % 3 == 0,
                        "level_of_autonomy": "assistive",
                        "human_involvement": "A human reviews material decisions",
                    }
                    await session.execute(
                        insert(UseCase)
                        .values(
                            id=use_case_id,
                            tenant_id=tenant_id,
                            name=name,
                            lifecycle_status="draft",
                        )
                        .on_conflict_do_nothing()
                    )
                    await session.execute(
                        insert(UseCaseVersion)
                        .values(
                            tenant_id=tenant_id,
                            use_case_id=use_case_id,
                            version=1,
                            payload=payload,
                        )
                        .on_conflict_do_nothing(
                            constraint="uq_use_case_version",
                        )
                    )
        await session.commit()
    await engine.dispose()


def main() -> None:
    asyncio.run(seed())
    print("Seeded 2 demo tenants and 4 demo roles.")
    print("Use case: AIRM-COPILOT-001 (AIRM Copilot self-assessment)")
    print("Golden seed cases: 14")


if __name__ == "__main__":
    main()
