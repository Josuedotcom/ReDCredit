from dataclasses import replace
from datetime import date, datetime
from decimal import Decimal

from redcredit.domain.entities.comprobante import Comprobante
from redcredit.domain.entities.cuota_programada import CuotaProgramada
from redcredit.domain.entities.pago import Pago
from redcredit.domain.exceptions import CreditoYaPagadoError, PagoExcedeSaldoTotalError
from redcredit.domain.ports.credito_repository import CreditoRepository
from redcredit.domain.services.estado_credito import ESTADOS_AUTOMATICOS, calcular_estado_automatico
from redcredit.domain.services.mora import calcular_mora_acumulada
from redcredit.domain.services.saldos import calcular_saldo_pendiente

_CERO = Decimal("0.00")


class RegistrarPago:
    """Caso de uso: registra un pago contra un Credito dentro del agregado
    Credito (AD-2) -- orquesta el algoritmo completo de asignación (ver
    Design Notes de la Historia 6): mora primero, luego saldo de la cuota
    actual, cascada del excedente sobre cuotas futuras, y opcionalmente un
    abono a capital que cancela cuotas finales completas.
    """

    def __init__(self, credito_repositorio: CreditoRepository) -> None:
        self._credito_repositorio = credito_repositorio

    def ejecutar(
        self,
        credito_id: int,
        monto_total: Decimal,
        usuario_id: int,
        abono_a_capital: bool = False,
        rutas_comprobante: list[str] | None = None,
        fecha_abono: date | None = None,
    ) -> list[Pago]:
        if fecha_abono is None:
            fecha_abono = date.today()
        if rutas_comprobante is None:
            rutas_comprobante = []
        if monto_total <= 0:
            raise ValueError("monto_total debe ser mayor a cero")

        credito = self._credito_repositorio.get_by_id(credito_id)
        # Ordenado por numero_cuota (contrato del puerto) -- imprescindible
        # para encontrar cuota_actual y cascadear en la secuencia correcta.
        cronograma = self._credito_repositorio.get_cronograma(credito_id)
        pagos_existentes = self._credito_repositorio.get_pagos(credito_id)

        # Extraído a domain/services/saldos.py (Historia 7) -- la misma fórmula
        # la necesita calcular_estado_automatico para no duplicarla.
        saldos_pendientes = calcular_saldo_pendiente(cronograma, pagos_existentes)

        def saldo_pendiente(cuota: CuotaProgramada) -> Decimal:
            return saldos_pendientes[cuota.id]

        cuota_actual = next((c for c in cronograma if saldo_pendiente(c) > 0), None)
        if cuota_actual is None:
            # Cubre tanto "todas las cuotas ya cubiertas" como un credito_id
            # inexistente -- ningún CuotaProgramada apunta jamás a un Credito
            # que no existe, así que el Cronograma también sale vacío en ese
            # caso y este mismo branch aplica (ver CreditoYaPagadoError).
            raise CreditoYaPagadoError()

        if credito is None:
            # Defensivo: no debería ser alcanzable -- si credito_id no existe,
            # el Cronograma sale vacío (integridad referencial) y ya se lanzó
            # CreditoYaPagadoError arriba. Se trata igual como error de
            # dominio, nunca como un AttributeError crudo más abajo.
            raise CreditoYaPagadoError()
        if credito.valor_cuota <= 0:
            raise ValueError("el Credito tiene un valor_cuota inválido")
        if fecha_abono > date.today():
            raise ValueError("fecha_abono no puede ser en el futuro")
        if fecha_abono < credito.fecha_credito:
            raise ValueError("fecha_abono no puede ser anterior a la fecha del crédito")

        saldo_cuota_actual = saldo_pendiente(cuota_actual)
        mora = calcular_mora_acumulada(
            saldo_cuota_actual,
            credito.pct_mora,
            cuota_actual.fecha_vencimiento,
            credito.dias_gracia,
            fecha_abono,
        )
        lo_que_corresponde = saldo_cuota_actual + mora

        cuotas_posteriores = [c for c in cronograma if c.numero_cuota > cuota_actual.numero_cuota]
        saldo_total_credito = lo_que_corresponde + sum(
            (saldo_pendiente(c) for c in cuotas_posteriores), _CERO
        )
        if monto_total > saldo_total_credito:
            # Nunca una escritura parcial (Acceptance Criteria): se lanza
            # ANTES de tocar pagos_nuevos/cuotas_a_eliminar, así que
            # registrar_pago jamás se llama en este camino.
            raise PagoExcedeSaldoTotalError()

        pagos_nuevos: list[Pago] = []
        cuotas_a_eliminar: list[int] = []

        if monto_total <= lo_que_corresponde:
            # Partial o exact payment: un solo Pago, mora primero y el resto
            # a la cuota -- nunca al revés (Acceptance Criteria).
            mora_aplicada = min(monto_total, mora)
            cuota_aplicada = monto_total - mora_aplicada
            pagos_nuevos.append(
                Pago(
                    id=0,
                    credito_id=credito_id,
                    cuota_programada_id=cuota_actual.id,
                    fecha_abono=fecha_abono,
                    monto_total=monto_total,
                    monto_mora_aplicado=mora_aplicada,
                    monto_cuota_aplicado=cuota_aplicada,
                    monto_capital_aplicado=_CERO,
                    usuario_id=usuario_id,
                )
            )
        else:
            # Excedente: el primer Pago siempre cubre cuota_actual completa
            # (mora + su saldo completo) -- Design Notes paso 6.
            pagos_nuevos.append(
                Pago(
                    id=0,
                    credito_id=credito_id,
                    cuota_programada_id=cuota_actual.id,
                    fecha_abono=fecha_abono,
                    monto_total=lo_que_corresponde,
                    monto_mora_aplicado=mora,
                    monto_cuota_aplicado=saldo_cuota_actual,
                    monto_capital_aplicado=_CERO,
                    usuario_id=usuario_id,
                )
            )
            excedente = monto_total - lo_que_corresponde

            if not abono_a_capital:
                # Default: cascada en orden, un Pago por cuota que cubre
                # total o parcialmente -- mora=0 porque son cuotas futuras,
                # todavía no vencidas.
                for cuota in cuotas_posteriores:
                    if excedente <= 0:
                        break
                    saldo = saldo_pendiente(cuota)
                    if saldo <= 0:
                        continue
                    monto_aplicado = min(excedente, saldo)
                    pagos_nuevos.append(
                        Pago(
                            id=0,
                            credito_id=credito_id,
                            cuota_programada_id=cuota.id,
                            fecha_abono=fecha_abono,
                            monto_total=monto_aplicado,
                            monto_mora_aplicado=_CERO,
                            monto_cuota_aplicado=monto_aplicado,
                            monto_capital_aplicado=_CERO,
                            usuario_id=usuario_id,
                        )
                    )
                    excedente -= monto_aplicado
                # Guard defensivo -- el chequeo de saldo_total_credito de
                # arriba ya garantiza que esto nunca dispara; si dispara es
                # un bug interno, no una entrada de usuario válida.
                if excedente > 0:
                    raise PagoExcedeSaldoTotalError()
            else:
                # abono_a_capital=true: cancela cuotas finales completas,
                # contadas desde el final del Cronograma, y credita el resto
                # no exacto como un adelanto sobre la nueva última cuota.
                cuotas_a_cancelar_count = int(excedente // credito.valor_cuota)
                if cuotas_a_cancelar_count > len(cuotas_posteriores):
                    raise PagoExcedeSaldoTotalError()

                limite = len(cuotas_posteriores) - cuotas_a_cancelar_count
                cuotas_restantes = cuotas_posteriores[:limite]
                cuotas_canceladas = cuotas_posteriores[limite:]
                resto = excedente - (cuotas_a_cancelar_count * credito.valor_cuota)

                cuotas_a_eliminar = [c.id for c in cuotas_canceladas]
                capital_cancelado = cuotas_a_cancelar_count * credito.valor_cuota

                if cuotas_restantes:
                    # La PRÓXIMA cuota que queda (no la última del cronograma) --
                    # mantiene el mismo orden FIFO que usa la cascada por defecto.
                    # Cubre tanto el caso de resto>0 con cuotas canceladas, como
                    # cuotas_a_cancelar_count=0 (ninguna cuota cancelada, todo el
                    # excedente es un adelanto puro a la cuota siguiente).
                    nueva_ultima_cuota = cuotas_restantes[0]
                    pagos_nuevos.append(
                        Pago(
                            id=0,
                            credito_id=credito_id,
                            cuota_programada_id=nueva_ultima_cuota.id,
                            fecha_abono=fecha_abono,
                            monto_total=excedente,
                            monto_mora_aplicado=_CERO,
                            monto_cuota_aplicado=resto,
                            monto_capital_aplicado=capital_cancelado,
                            usuario_id=usuario_id,
                        )
                    )
                else:
                    # Se cancelaron TODAS las cuotas posteriores -- no queda
                    # ninguna cuota "siguiente" a la cual atar un segundo Pago.
                    # `resto` es matemáticamente 0 en este caso (el excedente
                    # nunca puede superar la suma de saldos de las posteriores,
                    # ver PagoExcedeSaldoTotalError arriba), así que no hay nada
                    # que fusionar salvo el capital: se agrega al PRIMER Pago
                    # (el de cuota_actual) en vez de crear un segundo Pago atado
                    # a la misma cuota, que duplicaría lo aplicado sobre ella.
                    pagos_nuevos[0] = replace(
                        pagos_nuevos[0], monto_capital_aplicado=capital_cancelado
                    )

        # Siempre atados al primer Pago generado (el de cuota_actual) --
        # Design Notes paso 7. pago_id=0 es un placeholder: el repositorio lo
        # resuelve al id real del primer Pago tras el flush.
        comprobantes = [
            Comprobante(id=0, pago_id=0, ruta_archivo=ruta, fecha_subida=datetime.min)
            for ruta in rutas_comprobante
        ]

        # Estado automático (Historia 7): solo si el Credito sigue "bajo
        # control" del motor automático -- si ya es REFINANCIADO/INACTIVO se
        # deja en None (FR-16: el motor automático nunca lo toca). Proyecta el
        # Cronograma/Pagos post-pago (ya en memoria, sin I/O extra) a través de
        # calcular_estado_automatico y lo escribe en la MISMA transacción que
        # el Pago (AD-2) -- nunca un commit separado.
        nuevo_estado: str | None = None
        if credito.estado in ESTADOS_AUTOMATICOS:
            cronograma_posterior = [c for c in cronograma if c.id not in cuotas_a_eliminar]
            pagos_posteriores = pagos_existentes + pagos_nuevos
            nuevo_estado = calcular_estado_automatico(
                cronograma_posterior, pagos_posteriores, credito.dias_gracia, fecha_referencia=fecha_abono
            )

        return self._credito_repositorio.registrar_pago(
            pagos_nuevos, comprobantes, cuotas_a_eliminar, nuevo_estado
        )
