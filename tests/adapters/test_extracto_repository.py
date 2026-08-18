from datetime import date
from decimal import Decimal

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from redcredit.adapters.persistence.db import Base
from redcredit.adapters.persistence.extracto_repository import SqlAlchemyExtractoRepository
from redcredit.adapters.persistence.models import ClienteModel, CreditoModel, UsuarioModel
from redcredit.domain.entities.extracto_generado import ExtractoGenerado

# SQLite en memoria: confirma el mapeo de campos, igual que
# test_credito_repository.py/test_pago_repository.py.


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

        credito = CreditoModel(
            cliente_id=cliente.id,
            fecha_credito=date(2025, 12, 1),
            modalidad="Mensual",
            monto_prestado=Decimal("30000.00"),
            tasa_interes=Decimal("3.00"),
            tasa_cobros_admin=Decimal("2.00"),
            cuotas=3,
            valor_cuota=Decimal("10000.00"),
            pct_mora=Decimal("5.00"),
            dias_gracia=5,
            estado="ACTIVO",
            pct_seguro_aplicado=Decimal("3.00"),
            pct_gestion_cupo_aplicado=Decimal("58.00"),
            pct_gestion_admin_aplicado=Decimal("39.00"),
            creado_por_usuario_id=usuario.id,
        )
        db_session.add(credito)
        db_session.commit()
        db_session.refresh(credito)

        db_session.info["credito_id"] = credito.id
        yield db_session
    engine.dispose()


@pytest.fixture
def repo(session: Session) -> SqlAlchemyExtractoRepository:
    return SqlAlchemyExtractoRepository(session)


@pytest.fixture
def credito_id(session: Session) -> int:
    return session.info["credito_id"]


def _extracto(credito_id: int, **overrides) -> ExtractoGenerado:
    from datetime import datetime

    base = dict(
        id=0,
        credito_id=credito_id,
        formato="pdf",
        fecha_generacion=datetime.min,
        snapshot_saldo=Decimal("25000.00"),
        snapshot_cuotas_pagadas=1,
        snapshot_cuotas_pendientes=2,
        snapshot_proximo_vencimiento=date(2026, 2, 1),
    )
    base.update(overrides)
    return ExtractoGenerado(**base)


def test_create_inserta_y_devuelve_con_id_real(repo: SqlAlchemyExtractoRepository, credito_id: int):
    extracto = _extracto(credito_id)

    creado = repo.create(extracto)

    assert creado.id != 0
    assert creado.credito_id == credito_id
    assert creado.formato == "pdf"
    assert creado.snapshot_saldo == Decimal("25000.00")
    assert creado.snapshot_cuotas_pagadas == 1
    assert creado.snapshot_cuotas_pendientes == 2
    assert creado.snapshot_proximo_vencimiento == date(2026, 2, 1)


def test_create_con_proximo_vencimiento_none_credito_terminado(
    repo: SqlAlchemyExtractoRepository, credito_id: int
):
    extracto = _extracto(
        credito_id,
        formato="excel",
        snapshot_saldo=Decimal("0.00"),
        snapshot_cuotas_pagadas=3,
        snapshot_cuotas_pendientes=0,
        snapshot_proximo_vencimiento=None,
    )

    creado = repo.create(extracto)

    assert creado.snapshot_proximo_vencimiento is None
    assert creado.snapshot_saldo == Decimal("0.00")


def test_list_by_credito_vacio_cuando_no_hay_extractos(repo: SqlAlchemyExtractoRepository, credito_id: int):
    assert repo.list_by_credito(credito_id) == []


def test_list_by_credito_devuelve_todos_ordenados_por_id(repo: SqlAlchemyExtractoRepository, credito_id: int):
    repo.create(_extracto(credito_id, formato="pdf"))
    repo.create(_extracto(credito_id, formato="excel"))
    repo.create(_extracto(credito_id, formato="captura"))

    historial = repo.list_by_credito(credito_id)

    assert len(historial) == 3
    assert [e.formato for e in historial] == ["pdf", "excel", "captura"]


def test_list_by_credito_de_otro_credito_no_se_mezclan(repo: SqlAlchemyExtractoRepository, credito_id: int):
    repo.create(_extracto(credito_id))

    assert repo.list_by_credito(9999) == []
