from datetime import date, datetime
from decimal import Decimal

import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from redcredit.adapters.persistence.credito_repository import SqlAlchemyCreditoRepository
from redcredit.adapters.persistence.db import Base
from redcredit.adapters.persistence.models import (
    ClienteModel,
    CreditoModel,
    CuotaProgramadaModel,
    UsuarioModel,
)
from redcredit.domain.entities.credito import Credito
from redcredit.domain.entities.cuota_programada import CuotaProgramada

# SQLite en memoria: no necesita Postgres real, solo confirma el mapeo de campos
# y que Credito + Cronograma se insertan atómicamente en una sola escritura (AD-2).


@pytest.fixture
def session() -> Session:
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    with Session(engine) as db_session:
        usuario = UsuarioModel(nombre="Ana", login="ana", password_hash="hash")
        db_session.add(usuario)
        cliente = ClienteModel(
            codigo="CLI-00001",
            nombre_apellidos="Ana Pérez",
            cedula="001-1111111-1",
            direccion="Calle 1",
            telefono="809-555-0001",
        )
        db_session.add(cliente)
        db_session.commit()
        db_session.refresh(usuario)
        db_session.refresh(cliente)
        db_session.info["usuario_id"] = usuario.id
        db_session.info["cliente_id"] = cliente.id
        yield db_session
    engine.dispose()


@pytest.fixture
def repo(session: Session) -> SqlAlchemyCreditoRepository:
    return SqlAlchemyCreditoRepository(session)


@pytest.fixture
def usuario_id(session: Session) -> int:
    return session.info["usuario_id"]


@pytest.fixture
def cliente_id(session: Session) -> int:
    return session.info["cliente_id"]


def _credito(cliente_id: int, usuario_id: int) -> Credito:
    return Credito(
        id=0,
        cliente_id=cliente_id,
        fecha_credito=date(2026, 8, 17),
        modalidad="Mensual",
        monto_prestado=Decimal("10000.00"),
        tasa_interes=Decimal("3.00"),
        tasa_cobros_admin=Decimal("2.00"),
        cuotas=3,
        valor_cuota=Decimal("3406.35"),
        pct_mora=Decimal("1.00"),
        dias_gracia=5,
        estado="ACTIVO",
        credito_anterior_id=None,
        pct_seguro_aplicado=Decimal("3.00"),
        pct_gestion_cupo_aplicado=Decimal("58.00"),
        pct_gestion_admin_aplicado=Decimal("39.00"),
        creado_por_usuario_id=usuario_id,
        creado_en=datetime.min,
    )


def _cuotas(monto_esperado: Decimal, n: int) -> list[CuotaProgramada]:
    return [
        CuotaProgramada(
            id=0,
            credito_id=0,
            numero_cuota=i,
            fecha_vencimiento=date(2026, 8 + i, 17),
            monto_esperado=monto_esperado,
        )
        for i in range(1, n + 1)
    ]


def test_create_persiste_credito_y_cronograma_completo_atomicamente(
    repo: SqlAlchemyCreditoRepository, session: Session, cliente_id: int, usuario_id: int
):
    credito = _credito(cliente_id, usuario_id)
    cuotas = _cuotas(Decimal("3406.35"), 3)

    creado = repo.create(credito, cuotas)

    assert creado.id is not None
    assert creado.cliente_id == cliente_id
    assert creado.valor_cuota == Decimal("3406.35")
    assert creado.estado == "ACTIVO"
    assert creado.pct_seguro_aplicado == Decimal("3.00")

    filas_cuotas = session.execute(
        select(CuotaProgramadaModel).where(CuotaProgramadaModel.credito_id == creado.id)
    ).scalars().all()
    assert len(filas_cuotas) == 3
    assert {f.numero_cuota for f in filas_cuotas} == {1, 2, 3}
    assert all(f.monto_esperado == Decimal("3406.35") for f in filas_cuotas)


def test_get_by_id_devuelve_los_mismos_campos_que_create(
    repo: SqlAlchemyCreditoRepository, cliente_id: int, usuario_id: int
):
    credito = _credito(cliente_id, usuario_id)
    creado = repo.create(credito, _cuotas(Decimal("3406.35"), 3))

    encontrado = repo.get_by_id(creado.id)

    assert encontrado is not None
    assert encontrado == creado


def test_get_by_id_devuelve_none_si_no_existe(repo: SqlAlchemyCreditoRepository):
    assert repo.get_by_id(9999) is None


def test_numero_cuota_duplicado_en_el_mismo_credito_viola_la_restriccion_unica(
    session: Session, cliente_id: int, usuario_id: int
):
    # Restriccion uq_cuota_programada_credito_numero -- ninguna corrida futura
    # de create() (con un bug, o llamada dos veces) puede dejar dos filas con
    # el mismo (credito_id, numero_cuota).
    credito_modelo = CreditoModel(
        cliente_id=cliente_id,
        fecha_credito=date(2026, 8, 17),
        modalidad="Mensual",
        monto_prestado=Decimal("10000.00"),
        tasa_interes=Decimal("3.00"),
        tasa_cobros_admin=Decimal("2.00"),
        cuotas=1,
        valor_cuota=Decimal("10000.00"),
        pct_mora=Decimal("1.00"),
        dias_gracia=5,
        estado="ACTIVO",
        pct_seguro_aplicado=Decimal("3.00"),
        pct_gestion_cupo_aplicado=Decimal("58.00"),
        pct_gestion_admin_aplicado=Decimal("39.00"),
        creado_por_usuario_id=usuario_id,
    )
    session.add(credito_modelo)
    session.flush()

    session.add(
        CuotaProgramadaModel(
            credito_id=credito_modelo.id,
            numero_cuota=1,
            fecha_vencimiento=date(2026, 9, 17),
            monto_esperado=Decimal("10000.00"),
        )
    )
    session.flush()

    session.add(
        CuotaProgramadaModel(
            credito_id=credito_modelo.id,
            numero_cuota=1,  # mismo numero_cuota que la fila anterior
            fecha_vencimiento=date(2026, 10, 17),
            monto_esperado=Decimal("10000.00"),
        )
    )
    with pytest.raises(Exception):  # IntegrityError de SQLAlchemy
        session.flush()


def test_list_by_cliente_devuelve_solo_los_creditos_de_ese_cliente(
    repo: SqlAlchemyCreditoRepository, cliente_id: int, usuario_id: int
):
    repo.create(_credito(cliente_id, usuario_id), _cuotas(Decimal("3406.35"), 3))
    repo.create(_credito(cliente_id, usuario_id), _cuotas(Decimal("3406.35"), 3))

    creditos = repo.list_by_cliente(cliente_id)

    assert len(creditos) == 2


def test_list_by_cliente_sin_creditos_devuelve_lista_vacia(
    repo: SqlAlchemyCreditoRepository, cliente_id: int
):
    assert repo.list_by_cliente(cliente_id) == []


# --- list_all (Historia 9) ---


def test_list_all_devuelve_todos_los_creditos_sin_filtro_por_cliente(
    repo: SqlAlchemyCreditoRepository, cliente_id: int, usuario_id: int
):
    repo.create(_credito(cliente_id, usuario_id), _cuotas(Decimal("3406.35"), 3))
    repo.create(_credito(cliente_id, usuario_id), _cuotas(Decimal("3406.35"), 3))

    creditos = repo.list_all()

    assert len(creditos) == 2


def test_list_all_sin_creditos_devuelve_lista_vacia(repo: SqlAlchemyCreditoRepository):
    assert repo.list_all() == []


# --- Estado automático / manual (Historia 7) ---


def test_actualizar_estado_automatico_actualiza_solo_el_estado(
    repo: SqlAlchemyCreditoRepository, cliente_id: int, usuario_id: int
):
    creado = repo.create(_credito(cliente_id, usuario_id), _cuotas(Decimal("3406.35"), 3))

    actualizado = repo.actualizar_estado_automatico(creado.id, "ATRASADO")

    assert actualizado.estado == "ATRASADO"
    # El motor automático nunca toca los campos de auditoría manual.
    assert actualizado.estado_modificado_por_usuario_id is None
    assert actualizado.estado_modificado_en is None


def test_cambiar_estado_manual_registra_estado_y_auditoria(
    repo: SqlAlchemyCreditoRepository, cliente_id: int, usuario_id: int
):
    creado = repo.create(_credito(cliente_id, usuario_id), _cuotas(Decimal("3406.35"), 3))

    actualizado = repo.cambiar_estado_manual(creado.id, "REFINANCIADO", usuario_id)

    assert actualizado.estado == "REFINANCIADO"
    assert actualizado.estado_modificado_por_usuario_id == usuario_id
    assert actualizado.estado_modificado_en is not None
