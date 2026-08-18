import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from redcredit.adapters.persistence.cliente_repository import SqlAlchemyClienteRepository
from redcredit.adapters.persistence.db import Base
from redcredit.domain.exceptions import CedulaDuplicadaError

# SQLite en memoria: no necesita Postgres real, solo confirma el mapeo de
# campos entre ClienteModel y la entidad de dominio Cliente, y el ILIKE search.


@pytest.fixture
def session() -> Session:
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    with Session(engine) as db_session:
        yield db_session
    engine.dispose()


@pytest.fixture
def repo(session: Session) -> SqlAlchemyClienteRepository:
    return SqlAlchemyClienteRepository(session)


def test_create_persiste_y_genera_codigo_a_partir_del_id(repo: SqlAlchemyClienteRepository):
    cliente = repo.create(
        nombre_apellidos="Ana Pérez", cedula="001-1111111-1", direccion="Calle 1", telefono="809-555-0001"
    )

    assert cliente.id is not None
    assert cliente.codigo == f"CLI-{cliente.id:05d}"
    assert cliente.nombre_apellidos == "Ana Pérez"
    assert cliente.cedula == "001-1111111-1"


def test_create_con_cedula_duplicada_lanza_cedula_duplicada_error(repo: SqlAlchemyClienteRepository):
    repo.create(nombre_apellidos="Ana Pérez", cedula="001-1111111-1", direccion="Calle 1", telefono="809-555-0001")

    with pytest.raises(CedulaDuplicadaError):
        repo.create(
            nombre_apellidos="Otro Nombre", cedula="001-1111111-1", direccion="Calle X", telefono="809-555-9999"
        )


def test_get_by_id_devuelve_los_mismos_campos_que_create(repo: SqlAlchemyClienteRepository):
    creado = repo.create(
        nombre_apellidos="Bruno Gómez", cedula="001-2222222-2", direccion="Calle 2", telefono="809-555-0002"
    )

    encontrado = repo.get_by_id(creado.id)

    assert encontrado is not None
    assert encontrado == creado


def test_get_by_id_devuelve_none_si_no_existe(repo: SqlAlchemyClienteRepository):
    assert repo.get_by_id(9999) is None


def test_get_by_cedula_devuelve_none_si_no_existe(repo: SqlAlchemyClienteRepository):
    assert repo.get_by_cedula("000-0000000-0") is None


def test_update_persiste_cambios_y_no_altera_el_codigo(repo: SqlAlchemyClienteRepository):
    creado = repo.create(
        nombre_apellidos="Carla Ruiz", cedula="001-3333333-3", direccion="Calle 3", telefono="809-555-0003"
    )

    actualizado = repo.update(
        creado.id,
        nombre_apellidos="Carla Ruiz de Sosa",
        cedula="001-3333333-3",
        direccion="Calle 3 Nueva",
        telefono="809-555-0033",
    )

    assert actualizado is not None
    assert actualizado.id == creado.id
    assert actualizado.codigo == creado.codigo
    assert actualizado.nombre_apellidos == "Carla Ruiz de Sosa"
    assert actualizado.direccion == "Calle 3 Nueva"


def test_update_hacia_cedula_de_otro_cliente_lanza_cedula_duplicada_error(repo: SqlAlchemyClienteRepository):
    """Ejercita la red de seguridad IntegrityError -> CedulaDuplicadaError de update()
    (mismo propósito que la de create(), pero disparada por un UPDATE en vez de un INSERT)."""
    primero = repo.create(
        nombre_apellidos="Ana Pérez", cedula="001-1111111-1", direccion="Calle 1", telefono="809-555-0001"
    )
    segundo = repo.create(
        nombre_apellidos="Bruno Gómez", cedula="001-2222222-2", direccion="Calle 2", telefono="809-555-0002"
    )

    with pytest.raises(CedulaDuplicadaError):
        repo.update(
            segundo.id,
            nombre_apellidos=segundo.nombre_apellidos,
            cedula=primero.cedula,
            direccion=segundo.direccion,
            telefono=segundo.telefono,
        )


def test_update_con_id_desconocido_devuelve_none(repo: SqlAlchemyClienteRepository):
    resultado = repo.update(
        9999, nombre_apellidos="Nadie", cedula="000-0000000-0", direccion="Calle Z", telefono="809-555-0000"
    )

    assert resultado is None


def test_search_encuentra_por_substring_parcial_sin_distinguir_mayusculas(repo: SqlAlchemyClienteRepository):
    repo.create(nombre_apellidos="Ana Pérez", cedula="001-1111111-1", direccion="Calle 1", telefono="809-555-0001")
    repo.create(nombre_apellidos="Bruno Gómez", cedula="001-2222222-2", direccion="Calle 2", telefono="809-555-0002")

    resultados = repo.search("pére")

    assert len(resultados) == 1
    assert resultados[0].nombre_apellidos == "Ana Pérez"


def test_search_encuentra_por_cedula_parcial(repo: SqlAlchemyClienteRepository):
    repo.create(nombre_apellidos="Ana Pérez", cedula="001-1111111-1", direccion="Calle 1", telefono="809-555-0001")

    resultados = repo.search("1111111")

    assert len(resultados) == 1
    assert resultados[0].cedula == "001-1111111-1"


def test_search_sin_coincidencias_devuelve_lista_vacia(repo: SqlAlchemyClienteRepository):
    repo.create(nombre_apellidos="Ana Pérez", cedula="001-1111111-1", direccion="Calle 1", telefono="809-555-0001")

    assert repo.search("no-existe-ningun-cliente-asi") == []
