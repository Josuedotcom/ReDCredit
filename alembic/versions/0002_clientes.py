"""clientes

Revision ID: 0002
Revises: 0001
Create Date: 2026-08-17

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision: str = "0002"
down_revision: Union[str, None] = "0001"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        "clientes",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("codigo", sa.String(length=20), nullable=False),
        sa.Column("nombre_apellidos", sa.String(length=160), nullable=False),
        sa.Column("cedula", sa.String(length=20), nullable=False),
        sa.Column("direccion", sa.String(length=255), nullable=False),
        sa.Column("telefono", sa.String(length=30), nullable=False),
    )
    op.create_index("ix_clientes_cedula", "clientes", ["cedula"], unique=True)


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index("ix_clientes_cedula", table_name="clientes")
    op.drop_table("clientes")
