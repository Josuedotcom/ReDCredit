"""estados

Revision ID: 0006
Revises: 0005
Create Date: 2026-08-17

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision: str = "0006"
down_revision: Union[str, None] = "0005"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column(
        "creditos", sa.Column("estado_modificado_por_usuario_id", sa.Integer(), nullable=True)
    )
    op.add_column(
        "creditos", sa.Column("estado_modificado_en", sa.DateTime(timezone=True), nullable=True)
    )
    op.create_foreign_key(
        "fk_creditos_estado_modificado_por_usuario_id_usuarios",
        "creditos",
        "usuarios",
        ["estado_modificado_por_usuario_id"],
        ["id"],
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_constraint(
        "fk_creditos_estado_modificado_por_usuario_id_usuarios", "creditos", type_="foreignkey"
    )
    op.drop_column("creditos", "estado_modificado_en")
    op.drop_column("creditos", "estado_modificado_por_usuario_id")
