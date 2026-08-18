from datetime import datetime, timezone
from decimal import Decimal

import pytest

from redcredit.application.gestion_configuracion_comision import CrearConfiguracionComision
from redcredit.domain.entities.configuracion_comision import ConfiguracionComision
from redcredit.domain.exceptions import ComisionInvalidaError


class FakeConfiguracionComisionRepository:
    """Fake en memoria: replica el contrato de SqlAlchemyConfiguracionComisionRepository
    (append-only, la más reciente creada es la vigente) sin DB (I/O matrix a nivel use case)."""

    def __init__(self) -> None:
        self._versiones: list[ConfiguracionComision] = []
        self._siguiente_id = 1

    def get_vigente(self) -> ConfiguracionComision | None:
        return self._versiones[-1] if self._versiones else None

    def create(
        self,
        pct_seguro: Decimal,
        pct_gestion_cupo: Decimal,
        pct_gestion_admin: Decimal,
        creado_por_usuario_id: int,
    ) -> ConfiguracionComision:
        configuracion = ConfiguracionComision(
            id=self._siguiente_id,
            pct_seguro=pct_seguro,
            pct_gestion_cupo=pct_gestion_cupo,
            pct_gestion_admin=pct_gestion_admin,
            vigente_desde=datetime.now(timezone.utc),
            activo=True,
            creado_por_usuario_id=creado_por_usuario_id,
        )
        self._siguiente_id += 1
        self._versiones.append(configuracion)
        return configuracion


@pytest.fixture
def repo() -> FakeConfiguracionComisionRepository:
    return FakeConfiguracionComisionRepository()


# --- CrearConfiguracionComision ---


def test_crear_configuracion_valida_devuelve_version_con_atribucion(repo):
    caso_uso = CrearConfiguracionComision(repo)

    configuracion = caso_uso.ejecutar(Decimal("3"), Decimal("58"), Decimal("39"), creado_por_usuario_id=7)

    assert configuracion.pct_seguro == Decimal("3")
    assert configuracion.pct_gestion_cupo == Decimal("58")
    assert configuracion.pct_gestion_admin == Decimal("39")
    assert configuracion.creado_por_usuario_id == 7
    assert configuracion.activo is True


def test_crear_configuracion_con_suma_distinta_de_100_lanza_error(repo):
    caso_uso = CrearConfiguracionComision(repo)

    with pytest.raises(ComisionInvalidaError):
        caso_uso.ejecutar(Decimal("3"), Decimal("58"), Decimal("39") - Decimal("1"), creado_por_usuario_id=7)

    # No debe insertar ninguna fila ante una suma inválida.
    assert repo.get_vigente() is None


def test_crear_configuracion_nunca_sobrescribe_una_version_anterior(repo):
    caso_uso = CrearConfiguracionComision(repo)

    primera = caso_uso.ejecutar(Decimal("3"), Decimal("58"), Decimal("39"), creado_por_usuario_id=7)
    segunda = caso_uso.ejecutar(Decimal("5"), Decimal("55"), Decimal("40"), creado_por_usuario_id=8)

    assert repo.get_vigente() == segunda
    assert primera.id != segunda.id
    assert primera in repo._versiones  # la anterior sigue intacta, solo se agregó una nueva
