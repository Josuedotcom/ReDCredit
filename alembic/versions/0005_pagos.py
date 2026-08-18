"""pagos

Revision ID: 0005
Revises: 0004
Create Date: 2026-08-17

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision: str = "0005"
down_revision: Union[str, None] = "0004"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        "pagos",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("credito_id", sa.Integer(), sa.ForeignKey("creditos.id"), nullable=False),
        sa.Column("cuota_programada_id", sa.Integer(), sa.ForeignKey("cuotas_programadas.id"), nullable=False),
        sa.Column("fecha_abono", sa.Date(), nullable=False),
        sa.Column("monto_total", sa.Numeric(12, 2), nullable=False),
        sa.Column("monto_mora_aplicado", sa.Numeric(12, 2), nullable=False),
        sa.Column("monto_cuota_aplicado", sa.Numeric(12, 2), nullable=False),
        sa.Column("monto_capital_aplicado", sa.Numeric(12, 2), nullable=False),
        sa.Column(
            "usuario_id",
            sa.Integer(),
            sa.ForeignKey("usuarios.id"),
            nullable=False,
        ),
    )
    op.create_index("ix_pagos_credito_id", "pagos", ["credito_id"])
    op.create_index("ix_pagos_cuota_programada_id", "pagos", ["cuota_programada_id"])

    op.create_table(
        "comprobantes",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("pago_id", sa.Integer(), sa.ForeignKey("pagos.id"), nullable=False),
        sa.Column("ruta_archivo", sa.String(length=255), nullable=False),
        sa.Column("fecha_subida", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_comprobantes_pago_id", "comprobantes", ["pago_id"])


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index("ix_comprobantes_pago_id", table_name="comprobantes")
    op.drop_table("comprobantes")
    op.drop_index("ix_pagos_cuota_programada_id", table_name="pagos")
    op.drop_index("ix_pagos_credito_id", table_name="pagos")
    op.drop_table("pagos")
