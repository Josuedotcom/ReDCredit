from datetime import date

from redcredit.domain.ports.credito_repository import CreditoRepository
from redcredit.domain.services.estado_credito import ESTADOS_AUTOMATICOS
from redcredit.domain.services.tablero import (
    CuotaProxima,
    DetalleCredito,
    KpisTablero,
    calcular_filas_proximas_cuotas,
    calcular_kpis,
)


def _cargar_detalles(credito_repositorio: CreditoRepository) -> list[DetalleCredito]:
    """Compartido por `ObtenerTablero` y `ObtenerProximasCuotas` -- mismo
    patrón `list_all()` + per-credito `get_cronograma`/`get_pagos` (Code Map),
    nunca duplicado entre los dos casos de uso."""
    detalles: list[DetalleCredito] = []
    for credito in credito_repositorio.list_all():
        if credito.estado in ESTADOS_AUTOMATICOS:
            # ACTIVO/ATRASADO/TERMINADO: el estado guardado puede estar
            # obsoleto (ningún GET /creditos/ de este cliente corrió el
            # self-heal), así que hace falta Cronograma+Pagos para recalcularlo
            # en vivo.
            cronograma = credito_repositorio.get_cronograma(credito.id)
            pagos = credito_repositorio.get_pagos(credito.id)
        else:
            # REFINANCIADO/INACTIVO: el estado guardado se respeta tal cual
            # (nunca se recalcula, Boundaries & Constraints) -- no hace falta
            # Cronograma, solo Pagos (tasa_recuperacion cuenta todo Pago sin
            # importar el estado).
            cronograma = []
            pagos = credito_repositorio.get_pagos(credito.id)
        detalles.append(DetalleCredito(credito=credito, cronograma=cronograma, pagos=pagos))
    return detalles


class ObtenerTablero:
    """Caso de uso: agrega los 7 KPIs de FR-21 sobre el portafolio completo,
    en vivo -- puramente de lectura, nunca escribe de vuelta `Credito.estado`
    (a diferencia del self-heal de Historia 7 en GET /creditos/). Ver Design
    Notes de la Historia 9 para por qué el recálculo en vivo (y no el
    `estado` guardado) es obligatorio acá.
    """

    def __init__(self, credito_repositorio: CreditoRepository) -> None:
        self._credito_repositorio = credito_repositorio

    def ejecutar(self) -> KpisTablero:
        detalles = _cargar_detalles(self._credito_repositorio)
        return calcular_kpis(detalles, date.today())


class ObtenerProximasCuotas:
    """Caso de uso (Historia 11): filas reales de cuotas atrasadas/próximas
    sobre el portafolio completo, en vivo -- mismo patrón `list_all()` +
    per-credito `get_cronograma`/`get_pagos` que `ObtenerTablero` (Code Map),
    puramente de lectura, nunca escribe de vuelta `Credito.estado`."""

    def __init__(self, credito_repositorio: CreditoRepository) -> None:
        self._credito_repositorio = credito_repositorio

    def ejecutar(self, dias_ventana: int) -> list[CuotaProxima]:
        detalles = _cargar_detalles(self._credito_repositorio)
        return calcular_filas_proximas_cuotas(detalles, date.today(), dias_ventana=dias_ventana)
