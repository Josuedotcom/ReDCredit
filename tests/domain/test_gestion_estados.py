from dataclasses import replace
from datetime import date, datetime, timezone
from decimal import Decimal

import pytest

from redcredit.application.gestion_estados import CambiarEstadoManual
from redcredit.domain.entities.credito import Credito
from redcredit.domain.exceptions import CreditoNoEncontradoError, EstadoInvalidoError

CREDITO = Credito(
    id=1,
    cliente_id=1,
    fecha_credito=date(2025, 12, 1),
    modalidad="Mensual",
    monto_prestado=Decimal("30000.00"),
    tasa_interes=Decimal("3"),
    tasa_cobros_admin=Decimal("2"),
    cuotas=3,
    valor_cuota=Decimal("10000.00"),
    pct_mora=Decimal("5"),
    dias_gracia=5,
    estado="ACTIVO",
    credito_anterior_id=None,
    pct_seguro_aplicado=Decimal("3"),
    pct_gestion_cupo_aplicado=Decimal("58"),
    pct_gestion_admin_aplicado=Decimal("39"),
    creado_por_usuario_id=7,
    creado_en=datetime.min,
)

USUARIO_ID = 9


class FakeCreditoRepository:
    """Fake mínimo: solo lo que CambiarEstadoManual necesita de CreditoRepository."""

    def __init__(self, credito: Credito | None) -> None:
        self._credito = credito

    def get_by_id(self, credito_id: int) -> Credito | None:
        if self._credito is not None and credito_id == self._credito.id:
            return self._credito
        return None

    def cambiar_estado_manual(self, credito_id: int, nuevo_estado: str, usuario_id: int) -> Credito:
        self._credito = replace(
            self._credito,
            estado=nuevo_estado,
            estado_modificado_por_usuario_id=usuario_id,
            estado_modificado_en=datetime.now(timezone.utc),
        )
        return self._credito


@pytest.fixture
def repo() -> FakeCreditoRepository:
    return FakeCreditoRepository(CREDITO)


# --- Cambio manual válido ---


def test_cambiar_estado_a_refinanciado_registra_auditoria(repo):
    caso_uso = CambiarEstadoManual(repo)

    credito = caso_uso.ejecutar(credito_id=1, nuevo_estado="REFINANCIADO", usuario_id=USUARIO_ID)

    assert credito.estado == "REFINANCIADO"
    assert credito.estado_modificado_por_usuario_id == USUARIO_ID
    assert credito.estado_modificado_en is not None


def test_cambiar_estado_a_inactivo_registra_auditoria(repo):
    caso_uso = CambiarEstadoManual(repo)

    credito = caso_uso.ejecutar(credito_id=1, nuevo_estado="INACTIVO", usuario_id=USUARIO_ID)

    assert credito.estado == "INACTIVO"
    assert credito.estado_modificado_por_usuario_id == USUARIO_ID
    assert credito.estado_modificado_en is not None


# --- Valor inválido (I/O Matrix) ---


def test_cambiar_a_un_estado_automatico_lanza_estado_invalido(repo):
    # ACTIVO/ATRASADO/TERMINADO son exclusivos del motor automático -- nunca
    # un valor válido para un cambio manual (FR-16).
    caso_uso = CambiarEstadoManual(repo)

    with pytest.raises(EstadoInvalidoError):
        caso_uso.ejecutar(credito_id=1, nuevo_estado="ACTIVO", usuario_id=USUARIO_ID)


def test_cambiar_a_un_string_arbitrario_lanza_estado_invalido(repo):
    caso_uso = CambiarEstadoManual(repo)

    with pytest.raises(EstadoInvalidoError):
        caso_uso.ejecutar(credito_id=1, nuevo_estado="LO_QUE_SEA", usuario_id=USUARIO_ID)


# --- Credito inexistente (I/O Matrix) ---


def test_cambiar_estado_de_credito_inexistente_lanza_credito_no_encontrado():
    repo = FakeCreditoRepository(None)
    caso_uso = CambiarEstadoManual(repo)

    with pytest.raises(CreditoNoEncontradoError):
        caso_uso.ejecutar(credito_id=999, nuevo_estado="REFINANCIADO", usuario_id=USUARIO_ID)


# --- Re-transición sobre un Credito ya manual-terminal ---


def test_cambiar_estado_de_un_credito_ya_refinanciado_lanza_estado_invalido():
    # Terminal por proceso de negocio (Design Notes): un segundo PATCH sobre un
    # Credito ya REFINANCIADO/INACTIVO sobrescribiría la auditoría del primer
    # cambio, perdiendo el "historial completo reconstruible" (FR-23) que
    # justifica no usar una tabla de log aparte.
    credito_refinanciado = replace(CREDITO, estado="REFINANCIADO")
    repo = FakeCreditoRepository(credito_refinanciado)
    caso_uso = CambiarEstadoManual(repo)

    with pytest.raises(EstadoInvalidoError):
        caso_uso.ejecutar(credito_id=1, nuevo_estado="INACTIVO", usuario_id=USUARIO_ID)


def test_cambiar_estado_de_un_credito_ya_inactivo_lanza_estado_invalido():
    credito_inactivo = replace(CREDITO, estado="INACTIVO")
    repo = FakeCreditoRepository(credito_inactivo)
    caso_uso = CambiarEstadoManual(repo)

    with pytest.raises(EstadoInvalidoError):
        caso_uso.ejecutar(credito_id=1, nuevo_estado="REFINANCIADO", usuario_id=USUARIO_ID)


def test_credito_inexistente_se_valida_antes_que_el_estado_invalido():
    # credito_id inexistente + nuevo_estado también inválido: debe lanzar
    # CreditoNoEncontradoError (chequeo de existencia primero), no EstadoInvalidoError.
    repo = FakeCreditoRepository(None)
    caso_uso = CambiarEstadoManual(repo)

    with pytest.raises(CreditoNoEncontradoError):
        caso_uso.ejecutar(credito_id=999, nuevo_estado="LO_QUE_SEA", usuario_id=USUARIO_ID)
