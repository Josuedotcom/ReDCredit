from datetime import date, datetime
from decimal import Decimal

from redcredit.domain.entities.extracto_generado import ExtractoGenerado
from redcredit.domain.exceptions import ClienteNoEncontradoError, CreditoNoEncontradoError, FormatoExtractoInvalidoError
from redcredit.domain.ports.cliente_repository import ClienteRepository
from redcredit.domain.ports.credito_repository import CreditoRepository
from redcredit.domain.ports.exportador_extracto import DatosExtracto, ExportadorExtracto
from redcredit.domain.ports.extracto_repository import ExtractoRepository
from redcredit.domain.services.mora import calcular_mora_acumulada
from redcredit.domain.services.saldos import calcular_saldo_pendiente

_CERO = Decimal("0.00")

# Únicos 3 formatos soportados (Boundaries & Constraints) -- cualquier otro
# valor se rechaza ANTES de tocar Credito/Cronograma/Pagos o el port de
# renderizado.
_FORMATOS_VALIDOS = frozenset({"pdf", "excel", "captura"})


class GenerarExtracto:
    """Caso de uso: computa un snapshot congelado (saldo, cuotas
    pagadas/pendientes, próximo vencimiento) del Credito a partir de su
    Cronograma + Pagos actuales, lo persiste como un ExtractoGenerado, y
    delega el renderizado al ExportadorExtracto -- devuelve los bytes del
    archivo junto con la fila persistida (AD-4: los valores nunca se
    re-derivan después de este punto).
    """

    def __init__(
        self,
        credito_repositorio: CreditoRepository,
        cliente_repositorio: ClienteRepository,
        extracto_repositorio: ExtractoRepository,
        exportador: ExportadorExtracto,
    ) -> None:
        self._credito_repositorio = credito_repositorio
        self._cliente_repositorio = cliente_repositorio
        self._extracto_repositorio = extracto_repositorio
        self._exportador = exportador

    def ejecutar(self, credito_id: int, formato: str) -> tuple[bytes, ExtractoGenerado]:
        if formato not in _FORMATOS_VALIDOS:
            # Antes de cualquier I/O de Credito/Cronograma/Pagos (Boundaries &
            # Constraints): ni una consulta de más se hace con un formato inválido.
            raise FormatoExtractoInvalidoError()

        credito = self._credito_repositorio.get_by_id(credito_id)
        if credito is None:
            raise CreditoNoEncontradoError()

        cliente = self._cliente_repositorio.get_by_id(credito.cliente_id)
        if cliente is None:
            # Defensivo: no debería ser alcanzable -- credito.cliente_id es una FK
            # hacia clientes.id, así que un Credito persistido siempre referencia
            # un Cliente existente. Se trata igual como error de dominio, nunca
            # como un AttributeError crudo más abajo (mismo patrón que
            # RegistrarPago, application/gestion_pagos.py).
            raise ClienteNoEncontradoError()

        # Ordenado por numero_cuota (contrato del puerto) -- misma fórmula que
        # RegistrarPago (Historia 6) reutilizada vía domain/services/saldos.py.
        cronograma = self._credito_repositorio.get_cronograma(credito_id)
        pagos = self._credito_repositorio.get_pagos(credito_id)
        saldos_pendientes = calcular_saldo_pendiente(cronograma, pagos)

        cuota_actual = next((c for c in cronograma if saldos_pendientes[c.id] > 0), None)
        cuotas_pendientes = sum(1 for c in cronograma if saldos_pendientes[c.id] > 0)
        cuotas_pagadas = len(cronograma) - cuotas_pendientes

        if cuota_actual is None:
            # TERMINADO (o sin Cronograma): ningún saldo, ninguna cuota
            # pendiente, ningún próximo vencimiento (Boundaries & Constraints).
            snapshot_saldo = _CERO
            snapshot_proximo_vencimiento: date | None = None
        else:
            # Misma fórmula exacta que RegistrarPago (Historia 6): mora de la
            # cuota actual + saldo pendiente de TODAS las cuotas, evaluada a
            # la fecha de hoy -- nunca la fecha de vencimiento del Credito.
            mora = calcular_mora_acumulada(
                saldos_pendientes[cuota_actual.id],
                credito.pct_mora,
                cuota_actual.fecha_vencimiento,
                credito.dias_gracia,
                date.today(),
            )
            snapshot_saldo = sum((saldos_pendientes[c.id] for c in cronograma), _CERO) + mora
            snapshot_proximo_vencimiento = cuota_actual.fecha_vencimiento

        datos = DatosExtracto(
            cliente_nombre=cliente.nombre_apellidos,
            cliente_cedula=cliente.cedula,
            snapshot_saldo=snapshot_saldo,
            snapshot_cuotas_pagadas=cuotas_pagadas,
            snapshot_cuotas_pendientes=cuotas_pendientes,
            snapshot_proximo_vencimiento=snapshot_proximo_vencimiento,
        )
        archivo = self._exportador.generar(datos, formato)

        extracto = ExtractoGenerado(
            id=0,  # placeholder -- el repositorio asigna el id real al insertar
            credito_id=credito_id,
            formato=formato,
            fecha_generacion=datetime.min,  # placeholder -- la DB asigna el valor real (server_default)
            snapshot_saldo=snapshot_saldo,
            snapshot_cuotas_pagadas=cuotas_pagadas,
            snapshot_cuotas_pendientes=cuotas_pendientes,
            snapshot_proximo_vencimiento=snapshot_proximo_vencimiento,
        )
        extracto_persistido = self._extracto_repositorio.create(extracto)

        return archivo, extracto_persistido


class ListarHistorialExtractos:
    """Caso de uso: devuelve el Historial completo de ExtractoGenerado de un
    Credito (FR-19/FR-20) -- valores congelados leídos tal cual se
    persistieron, nunca recalculados (AD-4)."""

    def __init__(
        self,
        credito_repositorio: CreditoRepository,
        extracto_repositorio: ExtractoRepository,
    ) -> None:
        self._credito_repositorio = credito_repositorio
        self._extracto_repositorio = extracto_repositorio

    def ejecutar(self, credito_id: int) -> list[ExtractoGenerado]:
        if self._credito_repositorio.get_by_id(credito_id) is None:
            raise CreditoNoEncontradoError()
        return self._extracto_repositorio.list_by_credito(credito_id)
