from datetime import datetime, timezone

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from redcredit.adapters.persistence.models import (
    ComprobanteModel,
    CreditoModel,
    CuotaProgramadaModel,
    PagoModel,
)
from redcredit.domain.entities.comprobante import Comprobante
from redcredit.domain.entities.credito import Credito
from redcredit.domain.entities.cuota_programada import CuotaProgramada
from redcredit.domain.entities.pago import Pago
from redcredit.domain.exceptions import CreditoNoEncontradoError


def _a_entidad(modelo: CreditoModel) -> Credito:
    return Credito(
        id=modelo.id,
        cliente_id=modelo.cliente_id,
        fecha_credito=modelo.fecha_credito,
        modalidad=modelo.modalidad,
        monto_prestado=modelo.monto_prestado,
        tasa_interes=modelo.tasa_interes,
        tasa_cobros_admin=modelo.tasa_cobros_admin,
        cuotas=modelo.cuotas,
        valor_cuota=modelo.valor_cuota,
        pct_mora=modelo.pct_mora,
        dias_gracia=modelo.dias_gracia,
        estado=modelo.estado,
        credito_anterior_id=modelo.credito_anterior_id,
        pct_seguro_aplicado=modelo.pct_seguro_aplicado,
        pct_gestion_cupo_aplicado=modelo.pct_gestion_cupo_aplicado,
        pct_gestion_admin_aplicado=modelo.pct_gestion_admin_aplicado,
        creado_por_usuario_id=modelo.creado_por_usuario_id,
        creado_en=modelo.creado_en,
        estado_modificado_por_usuario_id=modelo.estado_modificado_por_usuario_id,
        estado_modificado_en=modelo.estado_modificado_en,
    )


def _cuota_a_entidad(modelo: CuotaProgramadaModel) -> CuotaProgramada:
    return CuotaProgramada(
        id=modelo.id,
        credito_id=modelo.credito_id,
        numero_cuota=modelo.numero_cuota,
        fecha_vencimiento=modelo.fecha_vencimiento,
        monto_esperado=modelo.monto_esperado,
    )


def _pago_a_entidad(modelo: PagoModel) -> Pago:
    return Pago(
        id=modelo.id,
        credito_id=modelo.credito_id,
        cuota_programada_id=modelo.cuota_programada_id,
        fecha_abono=modelo.fecha_abono,
        monto_total=modelo.monto_total,
        monto_mora_aplicado=modelo.monto_mora_aplicado,
        monto_cuota_aplicado=modelo.monto_cuota_aplicado,
        monto_capital_aplicado=modelo.monto_capital_aplicado,
        usuario_id=modelo.usuario_id,
    )


class SqlAlchemyCreditoRepository:
    """Implementación de CreditoRepository (domain/ports) sobre Postgres/SQLAlchemy."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def get_by_id(self, credito_id: int) -> Credito | None:
        modelo = self._session.get(CreditoModel, credito_id)
        return _a_entidad(modelo) if modelo is not None else None

    def create(self, credito: Credito, cuotas_programadas: list[CuotaProgramada]) -> Credito:
        modelo = CreditoModel(
            cliente_id=credito.cliente_id,
            fecha_credito=credito.fecha_credito,
            modalidad=credito.modalidad,
            monto_prestado=credito.monto_prestado,
            tasa_interes=credito.tasa_interes,
            tasa_cobros_admin=credito.tasa_cobros_admin,
            cuotas=credito.cuotas,
            valor_cuota=credito.valor_cuota,
            pct_mora=credito.pct_mora,
            dias_gracia=credito.dias_gracia,
            estado=credito.estado,
            credito_anterior_id=credito.credito_anterior_id,
            pct_seguro_aplicado=credito.pct_seguro_aplicado,
            pct_gestion_cupo_aplicado=credito.pct_gestion_cupo_aplicado,
            pct_gestion_admin_aplicado=credito.pct_gestion_admin_aplicado,
            creado_por_usuario_id=credito.creado_por_usuario_id,
        )
        self._session.add(modelo)
        # flush (sin commit) asigna el id autoincremental sin cerrar la transacción,
        # necesario para poner credito_id en cada CuotaProgramada antes de confirmar.
        self._session.flush()

        for cuota in cuotas_programadas:
            self._session.add(
                CuotaProgramadaModel(
                    credito_id=modelo.id,
                    numero_cuota=cuota.numero_cuota,
                    fecha_vencimiento=cuota.fecha_vencimiento,
                    monto_esperado=cuota.monto_esperado,
                )
            )

        # Un solo commit para Credito + todo el Cronograma (AD-2): o se confirma
        # todo junto, o una excepción antes de este punto revierte la sesión
        # entera y no queda ningún Credito a medias.
        self._session.commit()
        self._session.refresh(modelo)
        return _a_entidad(modelo)

    def list_by_cliente(self, cliente_id: int) -> list[Credito]:
        modelos = self._session.scalars(
            select(CreditoModel).where(CreditoModel.cliente_id == cliente_id).order_by(CreditoModel.id)
        )
        return [_a_entidad(modelo) for modelo in modelos]

    def list_all(self) -> list[Credito]:
        # Un solo SELECT, sin filtro (Historia 9, Code Map) -- ObtenerTablero
        # agrega KPIs sobre el portafolio completo, nunca scoped a un cliente.
        modelos = self._session.scalars(select(CreditoModel).order_by(CreditoModel.id))
        return [_a_entidad(modelo) for modelo in modelos]

    def get_cronograma(self, credito_id: int) -> list[CuotaProgramada]:
        modelos = self._session.scalars(
            select(CuotaProgramadaModel)
            .where(CuotaProgramadaModel.credito_id == credito_id)
            .order_by(CuotaProgramadaModel.numero_cuota)
        )
        return [_cuota_a_entidad(modelo) for modelo in modelos]

    def get_pagos(self, credito_id: int) -> list[Pago]:
        modelos = self._session.scalars(
            select(PagoModel).where(PagoModel.credito_id == credito_id).order_by(PagoModel.id)
        )
        return [_pago_a_entidad(modelo) for modelo in modelos]

    def registrar_pago(
        self,
        pagos_nuevos: list[Pago],
        comprobantes: list[Comprobante],
        cuotas_a_eliminar: list[int],
        nuevo_estado: str | None = None,
    ) -> list[Pago]:
        modelos_pago: list[PagoModel] = []
        for pago in pagos_nuevos:
            modelo = PagoModel(
                credito_id=pago.credito_id,
                cuota_programada_id=pago.cuota_programada_id,
                fecha_abono=pago.fecha_abono,
                monto_total=pago.monto_total,
                monto_mora_aplicado=pago.monto_mora_aplicado,
                monto_cuota_aplicado=pago.monto_cuota_aplicado,
                monto_capital_aplicado=pago.monto_capital_aplicado,
                usuario_id=pago.usuario_id,
            )
            self._session.add(modelo)
            modelos_pago.append(modelo)

        # flush (sin commit) asigna los ids reales sin cerrar la transacción --
        # necesario para que Comprobante pueda referenciar el id real del
        # primer Pago antes de confirmar (Design Notes paso 7).
        self._session.flush()

        if comprobantes and modelos_pago:
            primer_pago_id = modelos_pago[0].id
            for comprobante in comprobantes:
                self._session.add(ComprobanteModel(pago_id=primer_pago_id, ruta_archivo=comprobante.ruta_archivo))

        if cuotas_a_eliminar:
            self._session.execute(delete(CuotaProgramadaModel).where(CuotaProgramadaModel.id.in_(cuotas_a_eliminar)))

        # Estado automático (Historia 7): escrito en la MISMA transacción que
        # los Pago/Comprobante/cuotas-eliminadas (AD-2) -- nunca un commit
        # separado. None significa "no tocar el estado" (RegistrarPago ya
        # decidió eso, ver application/gestion_pagos.py).
        if nuevo_estado is not None and modelos_pago:
            credito_id = modelos_pago[0].credito_id
            modelo_credito = self._session.get(CreditoModel, credito_id)
            if modelo_credito is None:
                raise CreditoNoEncontradoError()
            modelo_credito.estado = nuevo_estado

        # Un solo commit para Pagos + Comprobantes + eliminación de cuotas
        # canceladas por un abono a capital + estado automático (AD-2): o se
        # confirma todo junto, o una excepción antes de este punto revierte la
        # sesión entera sin dejar ninguna escritura parcial.
        self._session.commit()
        for modelo in modelos_pago:
            self._session.refresh(modelo)

        return [_pago_a_entidad(modelo) for modelo in modelos_pago]

    def actualizar_estado_automatico(self, credito_id: int, nuevo_estado: str) -> Credito:
        # Self-heal en lectura (Historia 7, Design Notes) -- escribe solo
        # `estado`, nunca los campos de auditoría manual (exclusivos de
        # cambiar_estado_manual). Single-row UPDATE + commit, mismo patrón que
        # create()/registrar_pago().
        modelo = self._session.get(CreditoModel, credito_id)
        if modelo is None:
            raise CreditoNoEncontradoError()
        modelo.estado = nuevo_estado
        self._session.commit()
        self._session.refresh(modelo)
        return _a_entidad(modelo)

    def cambiar_estado_manual(self, credito_id: int, nuevo_estado: str, usuario_id: int) -> Credito:
        # Cambio manual (FR-16): escribe estado + auditoría (FR-23) en una
        # sola escritura -- CambiarEstadoManual (application/gestion_estados.py)
        # ya validó que credito_id existe y nuevo_estado es válido antes de
        # llegar aquí.
        modelo = self._session.get(CreditoModel, credito_id)
        if modelo is None:
            raise CreditoNoEncontradoError()
        modelo.estado = nuevo_estado
        modelo.estado_modificado_por_usuario_id = usuario_id
        modelo.estado_modificado_en = datetime.now(timezone.utc)
        self._session.commit()
        self._session.refresh(modelo)
        return _a_entidad(modelo)
