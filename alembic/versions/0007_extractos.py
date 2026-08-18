"""extractos

Revision ID: 0007
Revises: 0006
Create Date: 2026-08-18

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision: str = "0007"
down_revision: Union[str, None] = "0006"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        "extractos_generados",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("credito_id", sa.Integer(), sa.ForeignKey("creditos.id"), nullable=False),
        sa.Column("formato", sa.String(length=20), nullable=False),
        sa.Column("fecha_generacion", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("snapshot_saldo", sa.Numeric(12, 2), nullable=False),
        sa.Column("snapshot_cuotas_pagadas", sa.Integer(), nullable=False),
        sa.Column("snapshot_cuotas_pendientes", sa.Integer(), nullable=False),
        sa.Column("snapshot_proximo_vencimiento", sa.Date(), nullable=True),
    )
    op.create_index("ix_extractos_generados_credito_id", "extractos_generados", ["credito_id"])


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index("ix_extractos_generados_credito_id", table_name="extractos_generados")
    op.drop_table("extractos_generados")
