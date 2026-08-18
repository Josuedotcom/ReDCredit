from calendar import monthrange
from datetime import date, datetime
from decimal import Decimal

from redcredit.domain.entities.credito import Credito
from redcredit.domain.entities.cuota_programada import CuotaProgramada
from redcredit.domain.exceptions import (
    ClienteNoEncontradoError,
    ConfiguracionComisionNoEncontradaError,
    CreditoNoEncontradoError,
)
from redcredit.domain.ports.cliente_repository import ClienteRepository
from redcredit.domain.ports.configuracion_comision_repository import ConfiguracionComisionRepository
from redcredit.domain.ports.credito_repository import CreditoRepository
from redcredit.domain.services.calculo_cuota import calcular_cuota

_MODALIDAD = "Mensual"  # PRD: fijo, no configurable -- nunca un campo del request.
_ESTADO_INICIAL = "ACTIVO"  # Story 7 posee la transición automática -- aquí es el único valor válido.


def _sumar_meses(fecha: date, meses: int) -> date:
    """fecha + N meses, con el día recortado al último día del mes destino si
    no existe (p.ej. 31-ene + 1 mes -> 28/29-feb, nunca 3-mar)."""
    mes_total = fecha.month - 1 + meses
    anio = fecha.year + mes_total // 12
    mes = mes_total % 12 + 1
    dia = min(fecha.day, monthrange(anio, mes)[1])
    return date(anio, mes, dia)


class CrearCredito:
    """Caso de uso: crea un Credito para un Cliente existente, calculando la
    cuota fija vía PMT y generando el Cronograma completo en una sola
    escritura atómica (AD-2).
    """

    def __init__(
        self,
        credito_repositorio: CreditoRepository,
        cliente_repositorio: ClienteRepository,
        configuracion_comision_repositorio: ConfiguracionComisionRepository,
    ) -> None:
        self._credito_repositorio = credito_repositorio
        self._cliente_repositorio = cliente_repositorio
        self._configuracion_comision_repositorio = configuracion_comision_repositorio

    def ejecutar(
        self,
        cliente_id: int,
        monto_prestado: Decimal,
        tasa_interes: Decimal,
        tasa_cobros_admin: Decimal,
        cuotas: int,
        pct_mora: Decimal,
        dias_gracia: int,
        creado_por_usuario_id: int,
        fecha_credito: date | None = None,
        credito_anterior_id: int | None = None,
    ) -> Credito:
        if self._cliente_repositorio.get_by_id(cliente_id) is None:
            raise ClienteNoEncontradoError()

        # Refinanciación (Historia 7, FR-17): opcional, pero cuando se da debe
        # referenciar un Credito existente del MISMO cliente -- FR-17 preserva
        # "la cadena completa de refinanciaciones" de un cliente; enlazar al
        # Credito de otro cliente rompería esa cadena. Solo enlaza el id,
        # ningún efecto cascada sobre el Credito anterior (eso es una acción
        # del operador aparte, ver Boundaries & Constraints).
        if credito_anterior_id is not None:
            anterior = self._credito_repositorio.get_by_id(credito_anterior_id)
            if anterior is None or anterior.cliente_id != cliente_id:
                raise CreditoNoEncontradoError()

        comision_vigente = self._configuracion_comision_repositorio.get_vigente()
        if comision_vigente is None:
            raise ConfiguracionComisionNoEncontradaError()

        # tasa_acumulada alimenta el PMT (confirmado con el usuario, replica el
        # Excel legado) -- tasa_interes y tasa_cobros_admin igual se guardan
        # por separado en Credito, tal como define el esquema del addendum.
        tasa_acumulada = tasa_interes + tasa_cobros_admin
        valor_cuota = calcular_cuota(monto_prestado, tasa_acumulada, cuotas)

        # Parámetro inyectable (default None -> hoy) para poder testear
        # deterministamente el recorte de fin de mes en _sumar_meses.
        if fecha_credito is None:
            fecha_credito = date.today()

        credito = Credito(
            id=0,  # placeholder -- el repositorio asigna el id real al insertar
            cliente_id=cliente_id,
            fecha_credito=fecha_credito,
            modalidad=_MODALIDAD,
            monto_prestado=monto_prestado,
            tasa_interes=tasa_interes,
            tasa_cobros_admin=tasa_cobros_admin,
            cuotas=cuotas,
            valor_cuota=valor_cuota,
            pct_mora=pct_mora,
            dias_gracia=dias_gracia,
            estado=_ESTADO_INICIAL,
            credito_anterior_id=credito_anterior_id,
            pct_seguro_aplicado=comision_vigente.pct_seguro,
            pct_gestion_cupo_aplicado=comision_vigente.pct_gestion_cupo,
            pct_gestion_admin_aplicado=comision_vigente.pct_gestion_admin,
            creado_por_usuario_id=creado_por_usuario_id,
            creado_en=datetime.min,  # placeholder -- la DB asigna el valor real (server_default)
        )

        # Cronograma eager (AD-2): una CuotaProgramada por cuota, fecha_vencimiento
        # un mes más separada por cada una, empezando un mes después de fecha_credito.
        cuotas_programadas = [
            CuotaProgramada(
                id=0,  # placeholder -- ver Credito.id arriba
                credito_id=0,  # placeholder -- el repositorio lo asigna tras el flush del Credito
                numero_cuota=numero,
                fecha_vencimiento=_sumar_meses(fecha_credito, numero),
                monto_esperado=valor_cuota,
            )
            for numero in range(1, cuotas + 1)
        ]

        return self._credito_repositorio.create(credito, cuotas_programadas)
