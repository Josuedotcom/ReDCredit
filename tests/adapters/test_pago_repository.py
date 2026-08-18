from datetime import date, datetime
from decimal import Decimal

import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from redcredit.adapters.persistence.credito_repository import SqlAlchemyCreditoRepository
from redcredit.adapters.persistence.db import Base
from redcredit.adapters.persistence.models import (
    ClienteModel,
    ComprobanteModel,
    CreditoModel,
    CuotaProgramadaModel,
    PagoModel,
    UsuarioModel,
)
from redcredit.domain.entities.comprobante import Comprobante
from redcredit.domain.entities.pago import Pago

# SQLite en memoria: confirma el mapeo de campos y que Pago + Comprobante +
# eliminación de CuotaProgramada se escriben atómicamente en una sola
# transacción (AD-2), igual que test_credito_repository.py para create().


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
        db_session.flush()

        cuotas = [
            CuotaProgramadaModel(
                credito_id=credito.id,
                numero_cuota=i,
                fecha_vencimiento=date(2026, i, 1),
                monto_esperado=Decimal("10000.00"),
            )
            for i in range(1, 4)
        ]
        db_session.add_all(cuotas)
        db_session.commit()
        for cuota in cuotas:
            db_session.refresh(cuota)

        db_session.info["usuario_id"] = usuario.id
        db_session.info["credito_id"] = credito.id
        db_session.info["cuota_ids"] = [c.id for c in cuotas]
        yield db_session
    engine.dispose()


@pytest.fixture
def repo(session: Session) -> SqlAlchemyCreditoRepository:
    return SqlAlchemyCreditoRepository(session)


@pytest.fixture
def usuario_id(session: Session) -> int:
    return session.info["usuario_id"]


@pytest.fixture
def credito_id(session: Session) -> int:
    return session.info["credito_id"]


@pytest.fixture
def cuota_ids(session: Session) -> list[int]:
    return session.info["cuota_ids"]


def _pago(credito_id: int, cuota_id: int, usuario_id: int, **overrides) -> Pago:
    base = dict(
        id=0,
        credito_id=credito_id,
        cuota_programada_id=cuota_id,
        fecha_abono=date(2026, 1, 16),
        monto_total=Decimal("15000.00"),
        monto_mora_aplicado=Decimal("5000.00"),
        monto_cuota_aplicado=Decimal("10000.00"),
        monto_capital_aplicado=Decimal("0.00"),
        usuario_id=usuario_id,
    )
    base.update(overrides)
    return Pago(**base)


def test_get_cronograma_devuelve_cuotas_ordenadas_por_numero_cuota(
    repo: SqlAlchemyCreditoRepository, credito_id: int
):
    cronograma = repo.get_cronograma(credito_id)

    assert len(cronograma) == 3
    assert [c.numero_cuota for c in cronograma] == [1, 2, 3]


def test_get_cronograma_de_credito_inexistente_devuelve_lista_vacia(repo: SqlAlchemyCreditoRepository):
    assert repo.get_cronograma(9999) == []


def test_get_pagos_vacio_cuando_no_hay_pagos_registrados(repo: SqlAlchemyCreditoRepository, credito_id: int):
    assert repo.get_pagos(credito_id) == []


def test_registrar_pago_inserta_un_pago_y_lo_devuelve_con_id_real(
    repo: SqlAlchemyCreditoRepository, credito_id: int, cuota_ids: list[int], usuario_id: int
):
    pago = _pago(credito_id, cuota_ids[0], usuario_id)

    pagos_creados = repo.registrar_pago([pago], [], [])

    assert len(pagos_creados) == 1
    assert pagos_creados[0].id != 0
    assert pagos_creados[0].monto_mora_aplicado == Decimal("5000.00")

    pagos_en_db = repo.get_pagos(credito_id)
    assert len(pagos_en_db) == 1
    assert pagos_en_db[0].cuota_programada_id == cuota_ids[0]


def test_registrar_pago_inserta_comprobante_atado_al_primer_pago(
    repo: SqlAlchemyCreditoRepository, session: Session, credito_id: int, cuota_ids: list[int], usuario_id: int
):
    pago = _pago(credito_id, cuota_ids[0], usuario_id)
    comprobante = Comprobante(id=0, pago_id=0, ruta_archivo="comprobantes/2026/foto1.jpg", fecha_subida=datetime.min)

    pagos_creados = repo.registrar_pago([pago], [comprobante], [])

    filas_comprobante = session.execute(select(ComprobanteModel)).scalars().all()
    assert len(filas_comprobante) == 1
    assert filas_comprobante[0].pago_id == pagos_creados[0].id
    assert filas_comprobante[0].ruta_archivo == "comprobantes/2026/foto1.jpg"


def test_registrar_pago_multiples_pagos_de_una_sola_llamada_se_insertan_todos(
    repo: SqlAlchemyCreditoRepository, credito_id: int, cuota_ids: list[int], usuario_id: int
):
    pago_1 = _pago(
        credito_id,
        cuota_ids[0],
        usuario_id,
        monto_total=Decimal("15000.00"),
        monto_mora_aplicado=Decimal("5000.00"),
        monto_cuota_aplicado=Decimal("10000.00"),
    )
    pago_2 = _pago(
        credito_id,
        cuota_ids[1],
        usuario_id,
        monto_total=Decimal("10000.00"),
        monto_mora_aplicado=Decimal("0.00"),
        monto_cuota_aplicado=Decimal("10000.00"),
    )

    pagos_creados = repo.registrar_pago([pago_1, pago_2], [], [])

    assert len(pagos_creados) == 2
    assert {p.id for p in pagos_creados} == {p.id for p in repo.get_pagos(credito_id)}


def test_registrar_pago_elimina_las_cuotas_canceladas_por_un_abono_a_capital(
    repo: SqlAlchemyCreditoRepository, session: Session, credito_id: int, cuota_ids: list[int], usuario_id: int
):
    pago_cuota_actual = _pago(
        credito_id,
        cuota_ids[0],
        usuario_id,
        monto_total=Decimal("10000.00"),
        monto_mora_aplicado=Decimal("0.00"),
        monto_cuota_aplicado=Decimal("10000.00"),
    )
    pago_capital = _pago(
        credito_id,
        cuota_ids[1],
        usuario_id,
        monto_total=Decimal("10000.00"),
        monto_mora_aplicado=Decimal("0.00"),
        monto_cuota_aplicado=Decimal("0.00"),
        monto_capital_aplicado=Decimal("10000.00"),
    )
    # La cuota 3 (la ultima) queda cancelada por el abono a capital.
    cuota_cancelada_id = cuota_ids[2]

    repo.registrar_pago([pago_cuota_actual, pago_capital], [], [cuota_cancelada_id])

    cronograma_restante = repo.get_cronograma(credito_id)
    assert len(cronograma_restante) == 2
    assert cuota_cancelada_id not in {c.id for c in cronograma_restante}

    fila_eliminada = session.get(CuotaProgramadaModel, cuota_cancelada_id)
    assert fila_eliminada is None


# --- Estado automático (Historia 7) ---


def test_registrar_pago_actualiza_el_estado_del_credito_cuando_se_pasa_nuevo_estado(
    repo: SqlAlchemyCreditoRepository, credito_id: int, cuota_ids: list[int], usuario_id: int
):
    pago = _pago(credito_id, cuota_ids[0], usuario_id)

    repo.registrar_pago([pago], [], [], nuevo_estado="ATRASADO")

    assert repo.get_by_id(credito_id).estado == "ATRASADO"


def test_registrar_pago_sin_nuevo_estado_no_toca_el_estado_del_credito(
    repo: SqlAlchemyCreditoRepository, credito_id: int, cuota_ids: list[int], usuario_id: int
):
    # Estado sembrado en un valor distinto del default ("ACTIVO") antes del
    # pago -- si nuevo_estado=None se ignorara silenciosamente y el valor
    # quedara "ACTIVO" de todas formas, este test no lo distinguiría de un
    # recálculo real que coincidiera con el default por casualidad.
    repo.actualizar_estado_automatico(credito_id, "ATRASADO")
    pago = _pago(credito_id, cuota_ids[0], usuario_id)

    repo.registrar_pago([pago], [], [])

    assert repo.get_by_id(credito_id).estado == "ATRASADO"
