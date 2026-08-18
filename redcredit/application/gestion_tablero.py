from datetime import date

from redcredit.domain.ports.credito_repository import CreditoRepository
from redcredit.domain.services.estado_credito import ESTADOS_AUTOMATICOS
from redcredit.domain.services.tablero import DetalleCredito, KpisTablero, calcular_kpis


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
        detalles: list[DetalleCredito] = []
        for credito in self._credito_repositorio.list_all():
            if credito.estado in ESTADOS_AUTOMATICOS:
                # ACTIVO/ATRASADO/TERMINADO: el estado guardado puede estar
                # obsoleto (ningún GET /creditos/ de este cliente corrió el
                # self-heal), así que hace falta Cronograma+Pagos para que
                # calcular_kpis lo recalcule en vivo.
                cronograma = self._credito_repositorio.get_cronograma(credito.id)
                pagos = self._credito_repositorio.get_pagos(credito.id)
            else:
                # REFINANCIADO/INACTIVO: el estado guardado se respeta tal
                # cual (nunca se recalcula, Boundaries & Constraints) -- no
                # hace falta Cronograma, solo Pagos (tasa_recuperacion cuenta
                # todo Pago sin importar el estado).
                cronograma = []
                pagos = self._credito_repositorio.get_pagos(credito.id)
            detalles.append(DetalleCredito(credito=credito, cronograma=cronograma, pagos=pagos))

        return calcular_kpis(detalles, date.today())
