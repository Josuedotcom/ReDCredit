import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from redcredit.adapters.persistence.db import Base
from redcredit.adapters.persistence.usuario_repository import SqlAlchemyUsuarioRepository

# SQLite en memoria: no necesita Postgres real, solo confirma el mapeo de
# campos entre UsuarioModel y la entidad de dominio Usuario.


@pytest.fixture
def session() -> Session:
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    with Session(engine) as db_session:
        yield db_session
    engine.dispose()


@pytest.fixture
def repo(session: Session) -> SqlAlchemyUsuarioRepository:
    return SqlAlchemyUsuarioRepository(session)


def test_create_persiste_y_devuelve_usuario_con_id_asignado(repo: SqlAlchemyUsuarioRepository):
    usuario = repo.create(nombre="Ana", login="ana", password_hash="hash-x")

    assert usuario.id is not None
    assert usuario.nombre == "Ana"
    assert usuario.login == "ana"
    assert usuario.password_hash == "hash-x"


def test_get_by_login_devuelve_los_mismos_campos_que_create(repo: SqlAlchemyUsuarioRepository):
    creado = repo.create(nombre="Bruno", login="bruno", password_hash="hash-y")

    encontrado = repo.get_by_login("bruno")

    assert encontrado is not None
    assert encontrado.id == creado.id
    assert encontrado.nombre == "Bruno"
    assert encontrado.login == "bruno"
    assert encontrado.password_hash == "hash-y"


def test_get_by_login_devuelve_none_si_no_existe(repo: SqlAlchemyUsuarioRepository):
    assert repo.get_by_login("no-existe") is None


def test_get_by_id_devuelve_los_mismos_campos_que_create(repo: SqlAlchemyUsuarioRepository):
    creado = repo.create(nombre="Carla", login="carla", password_hash="hash-z")

    encontrado = repo.get_by_id(creado.id)

    assert encontrado is not None
    assert encontrado.id == creado.id
    assert encontrado.nombre == "Carla"
    assert encontrado.login == "carla"
    assert encontrado.password_hash == "hash-z"


def test_get_by_id_devuelve_none_si_no_existe(repo: SqlAlchemyUsuarioRepository):
    assert repo.get_by_id(9999) is None
