"""Add Phase 3 LLM call audit fields.

Revision ID: 20261221_0002
Revises: 20261220_0001
"""

from collections.abc import Sequence

import sqlalchemy as sa

revision: str = "20261221_0002"
down_revision: str | None = "20261220_0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    from alembic import op as alembic_op

    alembic_op.add_column("llm_calls", sa.Column("assessment_id", sa.Uuid(), nullable=True))
    alembic_op.add_column(
        "llm_calls",
        sa.Column("prompt_hash", sa.String(length=64), nullable=False, server_default=""),
    )
    alembic_op.add_column(
        "llm_calls",
        sa.Column("estimated_cost", sa.Float(), nullable=False, server_default="0"),
    )
    alembic_op.add_column(
        "llm_calls",
        sa.Column("redacted_response", sa.Text(), nullable=False, server_default=""),
    )
    alembic_op.alter_column("llm_calls", "prompt_hash", server_default=None)
    alembic_op.alter_column("llm_calls", "estimated_cost", server_default=None)
    alembic_op.alter_column("llm_calls", "redacted_response", server_default=None)


def downgrade() -> None:
    from alembic import op

    op.drop_column("llm_calls", "redacted_response")
    op.drop_column("llm_calls", "estimated_cost")
    op.drop_column("llm_calls", "prompt_hash")
    op.drop_column("llm_calls", "assessment_id")
