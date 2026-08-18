"""configuracion_comision

Revision ID: 0003
Revises: 0002
Create Date: 2026-08-17

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision: str = "0003"
down_revision: Union[str, None] = "0002"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        "configuracion_comision",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("pct_seguro", sa.Numeric(5, 2), nullable=False),
        sa.Column("pct_gestion_cupo", sa.Numeric(5, 2), nullable=False),
        sa.Column("pct_gestion_admin", sa.Numeric(5, 2), nullable=False),
        sa.Column(
            "vigente_desde",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.Column("activo", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column(
            "creado_por_usuario_id",
            sa.Integer(),
            sa.ForeignKey("usuarios.id"),
            nullable=False,
        ),
    )
    op.create_index(
        "ix_configuracion_comision_vigente_desde", "configuracion_comision", ["vigente_desde"]
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index("ix_configuracion_comision_vigente_desde", table_name="configuracion_comision")
    op.drop_table("configuracion_comision")
