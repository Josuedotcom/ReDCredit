from sqlalchemy import or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from redcredit.adapters.persistence.models import ClienteModel
from redcredit.domain.entities.cliente import Cliente
from redcredit.domain.exceptions import CedulaDuplicadaError


def _a_entidad(modelo: ClienteModel) -> Cliente:
    return Cliente(
        id=modelo.id,
        codigo=modelo.codigo,
        nombre_apellidos=modelo.nombre_apellidos,
        cedula=modelo.cedula,
        direccion=modelo.direccion,
        telefono=modelo.telefono,
    )


class SqlAlchemyClienteRepository:
    """Implementación de ClienteRepository (domain/ports) sobre Postgres/SQLAlchemy."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def get_by_id(self, cliente_id: int) -> Cliente | None:
        modelo = self._session.get(ClienteModel, cliente_id)
        return _a_entidad(modelo) if modelo is not None else None

    def get_by_cedula(self, cedula: str) -> Cliente | None:
        modelo = self._session.execute(
            select(ClienteModel).where(ClienteModel.cedula == cedula)
        ).scalar_one_or_none()
        return _a_entidad(modelo) if modelo is not None else None

    def search(self, query: str) -> list[Cliente]:
        # Escapamos los comodines de LIKE/ILIKE (% y _) para que aparezcan en
        # la cédula o el nombre se traten como texto literal, no como wildcard.
        query_escapada = query.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
        patron = f"%{query_escapada}%"
        modelos = (
            self._session.execute(
                select(ClienteModel).where(
                    or_(
                        ClienteModel.nombre_apellidos.ilike(patron, escape="\\"),
                        ClienteModel.cedula.ilike(patron, escape="\\"),
                    )
                )
            )
            .scalars()
            .all()
        )
        return [_a_entidad(m) for m in modelos]

    def create(self, nombre_apellidos: str, cedula: str, direccion: str, telefono: str) -> Cliente:
        modelo = ClienteModel(
            codigo="",  # placeholder -- el codigo real depende del id, ver abajo
            nombre_apellidos=nombre_apellidos,
            cedula=cedula,
            direccion=direccion,
            telefono=telefono,
        )
        self._session.add(modelo)
        try:
            # flush (sin commit) asigna el id autoincremental sin cerrar la transacción,
            # necesario para derivar codigo = CLI-{id:05d} antes de confirmar.
            self._session.flush()
        except IntegrityError:
            # Red de seguridad ante condiciones de carrera: la unicidad de cédula
            # ya se valida en CrearCliente antes de llegar aquí (application/gestion_clientes.py).
            self._session.rollback()
            raise CedulaDuplicadaError() from None

        modelo.codigo = f"CLI-{modelo.id:05d}"
        self._session.commit()
        self._session.refresh(modelo)
        return _a_entidad(modelo)

    def update(
        self, cliente_id: int, nombre_apellidos: str, cedula: str, direccion: str, telefono: str
    ) -> Cliente | None:
        modelo = self._session.get(ClienteModel, cliente_id)
        if modelo is None:
            return None

        modelo.nombre_apellidos = nombre_apellidos
        modelo.cedula = cedula
        modelo.direccion = direccion
        modelo.telefono = telefono
        try:
            self._session.commit()
        except IntegrityError:
            # Misma red de seguridad que en create(): EditarCliente ya valida
            # unicidad de cédula (excluyendo el propio id) antes de llamar a update().
            self._session.rollback()
            raise CedulaDuplicadaError() from None

        self._session.refresh(modelo)
        return _a_entidad(modelo)
