from decimal import Decimal

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from redcredit.adapters.persistence.configuracion_comision_repository import (
    SqlAlchemyConfiguracionComisionRepository,
)
from redcredit.adapters.persistence.db import Base
from redcredit.adapters.persistence.models import UsuarioModel

# SQLite en memoria: no necesita Postgres real, solo confirma el mapeo de campos
# entre ConfiguracionComisionModel y la entidad de dominio ConfiguracionComision,
# y que get_vigente() siempre resuelve a la versión más reciente (AD-3).


@pytest.fixture
def session() -> Session:
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    with Session(engine) as db_session:
        # ConfiguracionComisionModel.creado_por_usuario_id es FK -> usuarios.id,
        # necesitamos un Usuario real para satisfacer la constraint.
        usuario = UsuarioModel(nombre="Ana", login="ana", password_hash="hash")
        db_session.add(usuario)
        db_session.commit()
        db_session.refresh(usuario)
        db_session.info["usuario_id"] = usuario.id
        yield db_session
    engine.dispose()


@pytest.fixture
def repo(session: Session) -> SqlAlchemyConfiguracionComisionRepository:
    return SqlAlchemyConfiguracionComisionRepository(session)


@pytest.fixture
def usuario_id(session: Session) -> int:
    return session.info["usuario_id"]


def test_get_vigente_devuelve_none_si_no_existe_ninguna(repo: SqlAlchemyConfiguracionComisionRepository):
    assert repo.get_vigente() is None


def test_create_persiste_y_atribuye_al_usuario(
    repo: SqlAlchemyConfiguracionComisionRepository, usuario_id: int
):
    configuracion = repo.create(
        pct_seguro=Decimal("3"),
        pct_gestion_cupo=Decimal("58"),
        pct_gestion_admin=Decimal("39"),
        creado_por_usuario_id=usuario_id,
    )

    assert configuracion.id is not None
    assert configuracion.pct_seguro == Decimal("3")
    assert configuracion.pct_gestion_cupo == Decimal("58")
    assert configuracion.pct_gestion_admin == Decimal("39")
    assert configuracion.creado_por_usuario_id == usuario_id
    assert configuracion.activo is True
    assert configuracion.vigente_desde is not None


def test_get_vigente_devuelve_la_ultima_creada_y_no_altera_la_anterior(
    repo: SqlAlchemyConfiguracionComisionRepository, usuario_id: int
):
    primera = repo.create(
        pct_seguro=Decimal("3"),
        pct_gestion_cupo=Decimal("58"),
        pct_gestion_admin=Decimal("39"),
        creado_por_usuario_id=usuario_id,
    )
    segunda = repo.create(
        pct_seguro=Decimal("5"),
        pct_gestion_cupo=Decimal("55"),
        pct_gestion_admin=Decimal("40"),
        creado_por_usuario_id=usuario_id,
    )

    vigente = repo.get_vigente()

    assert vigente is not None
    assert vigente.id == segunda.id
    assert vigente.pct_seguro == Decimal("5")

    # La primera versión sigue intacta en la DB -- append-only (AD-3).
    assert primera.id != segunda.id
    assert primera.pct_seguro == Decimal("3")
