"""Add tenant methodology versions.

Revision ID: 20261221_0004
Revises: 20261221_0003
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "20261221_0004"
down_revision: str | None = "20261221_0003"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "methodology_versions",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("version", sa.String(length=100), nullable=False),
        sa.Column("config", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenants.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "tenant_id",
            "version",
            name="uq_methodology_tenant_version",
        ),
    )
    op.create_index(
        "ix_methodology_versions_tenant_id",
        "methodology_versions",
        ["tenant_id"],
        unique=False,
    )
    op.execute("ALTER TABLE methodology_versions ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE methodology_versions FORCE ROW LEVEL SECURITY")
    op.execute(
        """
        CREATE POLICY methodology_tenant_policy ON methodology_versions
        USING (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid)
        WITH CHECK (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid)
        """
    )


def downgrade() -> None:
    op.execute("DROP POLICY IF EXISTS methodology_tenant_policy ON methodology_versions")
    op.drop_index(
        "ix_methodology_versions_tenant_id",
        table_name="methodology_versions",
    )
    op.drop_table("methodology_versions")
