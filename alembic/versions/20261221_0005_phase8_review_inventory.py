"""Add review and inventory tables.

Revision ID: 20261221_0005
Revises: 20261221_0004
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "20261221_0005"
down_revision: str | None = "20261221_0004"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _add_rls(table_name: str) -> None:
    op.execute(f"ALTER TABLE {table_name} ENABLE ROW LEVEL SECURITY")
    op.execute(f"ALTER TABLE {table_name} FORCE ROW LEVEL SECURITY")
    op.execute(
        f"""
        CREATE POLICY {table_name}_tenant_policy ON {table_name}
        USING (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid)
        WITH CHECK (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid)
        """
    )


def upgrade() -> None:
    op.create_table(
        "review_tasks",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("assessment_id", sa.Uuid(), nullable=False),
        sa.Column("use_case_id", sa.Uuid(), nullable=False),
        sa.Column("status", sa.String(length=30), nullable=False),
        sa.Column("packet", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenants.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("assessment_id", name="uq_review_task_assessment"),
    )
    op.create_index("ix_review_tasks_tenant_id", "review_tasks", ["tenant_id"])
    op.create_index("ix_review_tasks_assessment_id", "review_tasks", ["assessment_id"])
    op.create_index("ix_review_tasks_use_case_id", "review_tasks", ["use_case_id"])
    _add_rls("review_tasks")

    op.create_table(
        "review_decisions",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("review_task_id", sa.Uuid(), nullable=False),
        sa.Column("reviewer_subject", sa.String(length=255), nullable=False),
        sa.Column("decision", sa.String(length=30), nullable=False),
        sa.Column("reason", sa.Text(), nullable=True),
        sa.Column("new_tier", sa.String(length=20), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenants.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["review_task_id"], ["review_tasks.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_review_decisions_tenant_id", "review_decisions", ["tenant_id"])
    op.create_index("ix_review_decisions_review_task_id", "review_decisions", ["review_task_id"])
    _add_rls("review_decisions")

    op.create_table(
        "inventory_records",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("use_case_id", sa.Uuid(), nullable=False),
        sa.Column("assessment_id", sa.Uuid(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("lifecycle_status", sa.String(length=30), nullable=False),
        sa.Column("review_status", sa.String(length=30), nullable=False),
        sa.Column("payload", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenants.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "tenant_id",
            "use_case_id",
            "version",
            name="uq_inventory_tenant_use_case_version",
        ),
    )
    op.create_index("ix_inventory_records_tenant_id", "inventory_records", ["tenant_id"])
    op.create_index(
        "ix_inventory_records_tenant_use_case",
        "inventory_records",
        ["tenant_id", "use_case_id"],
    )
    _add_rls("inventory_records")


def downgrade() -> None:
    op.execute("DROP POLICY IF EXISTS inventory_records_tenant_policy ON inventory_records")
    op.drop_index("ix_inventory_records_tenant_use_case", table_name="inventory_records")
    op.drop_index("ix_inventory_records_tenant_id", table_name="inventory_records")
    op.drop_table("inventory_records")
    op.execute("DROP POLICY IF EXISTS review_decisions_tenant_policy ON review_decisions")
    op.drop_index("ix_review_decisions_review_task_id", table_name="review_decisions")
    op.drop_index("ix_review_decisions_tenant_id", table_name="review_decisions")
    op.drop_table("review_decisions")
    op.execute("DROP POLICY IF EXISTS review_tasks_tenant_policy ON review_tasks")
    op.drop_index("ix_review_tasks_use_case_id", table_name="review_tasks")
    op.drop_index("ix_review_tasks_assessment_id", table_name="review_tasks")
    op.drop_index("ix_review_tasks_tenant_id", table_name="review_tasks")
    op.drop_table("review_tasks")
