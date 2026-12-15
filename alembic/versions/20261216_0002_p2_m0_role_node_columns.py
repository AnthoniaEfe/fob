"""P2-M0: agent_role, graph_node on trace rows; variant_config_hash on runs.

Revision ID: 20261216_0002
Revises: 20261215_0001
Create Date: 2026-12-16

"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "20261216_0002"
down_revision: str | None = "20261215_0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "runs",
        sa.Column("variant_config_hash", sa.String(length=80), nullable=True),
    )
    for table in ("steps", "llm_calls", "tool_calls"):
        op.add_column(
            table,
            sa.Column(
                "agent_role",
                sa.String(length=64),
                nullable=False,
                server_default="single",
            ),
        )
        op.add_column(
            table,
            sa.Column(
                "graph_node",
                sa.String(length=64),
                nullable=False,
                server_default="single_agent",
            ),
        )


def downgrade() -> None:
    for table in ("tool_calls", "llm_calls", "steps"):
        op.drop_column(table, "graph_node")
        op.drop_column(table, "agent_role")
    op.drop_column("runs", "variant_config_hash")
