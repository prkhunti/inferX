"""Persist the LLM provider used for every inference request.

Revision ID: 002
Revises: 001
Create Date: 2026-07-26
"""

from __future__ import annotations

import sqlalchemy as sa

from alembic import op

revision: str = "002"
down_revision = "001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Add provider audit metadata to existing request rows."""
    op.add_column(
        "requests",
        sa.Column(
            "provider",
            sa.String(length=64),
            nullable=False,
            server_default="legacy",
        ),
    )
    op.alter_column("requests", "provider", server_default=None)
    op.create_index("ix_requests_provider", "requests", ["provider"])


def downgrade() -> None:
    """Remove provider audit metadata."""
    op.drop_index("ix_requests_provider", table_name="requests")
    op.drop_column("requests", "provider")
