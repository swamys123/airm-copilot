"""Add tenant-scoped bounded Q&A session storage.

Revision ID: 20261221_0006
Revises: 20261221_0005
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "20261221_0006"
down_revision: str | None = "20261221_0005"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "qa_sessions",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("session_id", sa.String(length=255), nullable=False),
        sa.Column("history", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenants.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("tenant_id", "session_id", name="uq_qa_tenant_session"),
    )
    op.create_index("ix_qa_sessions_tenant_id", "qa_sessions", ["tenant_id"])
    op.execute("ALTER TABLE qa_sessions ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE qa_sessions FORCE ROW LEVEL SECURITY")
    op.execute(
        """
        CREATE POLICY qa_sessions_tenant_policy ON qa_sessions
        USING (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid)
        WITH CHECK (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid)
        """
    )


def downgrade() -> None:
    op.execute("DROP POLICY IF EXISTS qa_sessions_tenant_policy ON qa_sessions")
    op.drop_index("ix_qa_sessions_tenant_id", table_name="qa_sessions")
    op.drop_table("qa_sessions")
