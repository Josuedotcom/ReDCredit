from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from redcredit.adapters.persistence.models import ConfiguracionComisionModel
from redcredit.domain.entities.configuracion_comision import ConfiguracionComision


def _a_entidad(modelo: ConfiguracionComisionModel) -> ConfiguracionComision:
    return ConfiguracionComision(
        id=modelo.id,
        pct_seguro=modelo.pct_seguro,
        pct_gestion_cupo=modelo.pct_gestion_cupo,
        pct_gestion_admin=modelo.pct_gestion_admin,
        vigente_desde=modelo.vigente_desde,
        activo=modelo.activo,
        creado_por_usuario_id=modelo.creado_por_usuario_id,
    )


class SqlAlchemyConfiguracionComisionRepository:
    """Implementación de ConfiguracionComisionRepository (domain/ports) sobre Postgres/SQLAlchemy."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def get_vigente(self) -> ConfiguracionComision | None:
        modelo = self._session.execute(
            select(ConfiguracionComisionModel)
            # activo=True: create() siempre inserta con activo=True hoy, pero filtrar
            # aquí hace que la columna cumpla lo que su nombre promete -- lista para una
            # futura función de desactivar una versión sin tocar el esquema.
            .where(ConfiguracionComisionModel.activo.is_(True))
            # id DESC es desempate ante vigente_desde empatado (misma marca de tiempo,
            # posible en tests o inserts muy seguidos) -- id creciente == orden de inserción.
            .order_by(
                ConfiguracionComisionModel.vigente_desde.desc(),
                ConfiguracionComisionModel.id.desc(),
            )
            .limit(1)
        ).scalar_one_or_none()
        return _a_entidad(modelo) if modelo is not None else None

    def create(
        self,
        pct_seguro: Decimal,
        pct_gestion_cupo: Decimal,
        pct_gestion_admin: Decimal,
        creado_por_usuario_id: int,
    ) -> ConfiguracionComision:
        modelo = ConfiguracionComisionModel(
            pct_seguro=pct_seguro,
            pct_gestion_cupo=pct_gestion_cupo,
            pct_gestion_admin=pct_gestion_admin,
            activo=True,
            creado_por_usuario_id=creado_por_usuario_id,
        )
        self._session.add(modelo)
        self._session.commit()
        self._session.refresh(modelo)
        return _a_entidad(modelo)
