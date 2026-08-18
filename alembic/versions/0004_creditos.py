"""creditos

Revision ID: 0004
Revises: 0003
Create Date: 2026-08-18

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision: str = "0004"
down_revision: Union[str, None] = "0003"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        "creditos",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("cliente_id", sa.Integer(), sa.ForeignKey("clientes.id"), nullable=False),
        sa.Column("fecha_credito", sa.Date(), nullable=False),
        sa.Column("modalidad", sa.String(length=20), nullable=False),
        sa.Column("monto_prestado", sa.Numeric(12, 2), nullable=False),
        sa.Column("tasa_interes", sa.Numeric(5, 2), nullable=False),
        sa.Column("tasa_cobros_admin", sa.Numeric(5, 2), nullable=False),
        sa.Column("cuotas", sa.Integer(), nullable=False),
        sa.Column("valor_cuota", sa.Numeric(12, 2), nullable=False),
        sa.Column("pct_mora", sa.Numeric(5, 2), nullable=False),
        sa.Column("dias_gracia", sa.Integer(), nullable=False),
        sa.Column("estado", sa.String(length=20), nullable=False),
        sa.Column("credito_anterior_id", sa.Integer(), sa.ForeignKey("creditos.id"), nullable=True),
        sa.Column("pct_seguro_aplicado", sa.Numeric(5, 2), nullable=False),
        sa.Column("pct_gestion_cupo_aplicado", sa.Numeric(5, 2), nullable=False),
        sa.Column("pct_gestion_admin_aplicado", sa.Numeric(5, 2), nullable=False),
        sa.Column(
            "creado_por_usuario_id",
            sa.Integer(),
            sa.ForeignKey("usuarios.id"),
            nullable=False,
        ),
        sa.Column("creado_en", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_creditos_cliente_id", "creditos", ["cliente_id"])

    op.create_table(
        "cuotas_programadas",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("credito_id", sa.Integer(), sa.ForeignKey("creditos.id"), nullable=False),
        sa.Column("numero_cuota", sa.Integer(), nullable=False),
        sa.Column("fecha_vencimiento", sa.Date(), nullable=False),
        sa.Column("monto_esperado", sa.Numeric(12, 2), nullable=False),
        sa.UniqueConstraint("credito_id", "numero_cuota", name="uq_cuota_programada_credito_numero"),
    )
    op.create_index("ix_cuotas_programadas_credito_id", "cuotas_programadas", ["credito_id"])


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index("ix_cuotas_programadas_credito_id", table_name="cuotas_programadas")
    op.drop_table("cuotas_programadas")
    op.drop_index("ix_creditos_cliente_id", table_name="creditos")
    op.drop_table("creditos")
