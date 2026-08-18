from typing import Protocol

from redcredit.domain.entities.comprobante import Comprobante
from redcredit.domain.entities.credito import Credito
from redcredit.domain.entities.cuota_programada import CuotaProgramada
from redcredit.domain.entities.pago import Pago


class CreditoRepository(Protocol):
    """Puerto de persistencia para Credito. Implementado en adapters/persistence/."""

    def get_by_id(self, credito_id: int) -> Credito | None:
        """Devuelve el Credito con ese id, o None si no existe."""
        ...

    def create(self, credito: Credito, cuotas_programadas: list[CuotaProgramada]) -> Credito:
        """Inserta el Credito y todo su Cronograma (CuotaProgramada) en una sola
        transacción atómica (AD-2) -- nunca deja un Credito a medio crear con
        un Cronograma incompleto o ausente. Devuelve el Credito con su id real."""
        ...

    def list_by_cliente(self, cliente_id: int) -> list[Credito]:
        """Historial completo de Creditos de un Cliente (PRD FR-4, prometido en
        la Historia 2 y entregado acá porque Credito recién existe desde esta
        historia)."""
        ...

    def list_all(self) -> list[Credito]:
        """Todos los Credito de todos los Cliente, sin scope alguno (Historia 9,
        primer método de este puerto sin scope por cliente) -- ObtenerTablero
        necesita el portafolio completo para agregar los 7 KPIs de FR-21."""
        ...

    def get_cronograma(self, credito_id: int) -> list[CuotaProgramada]:
        """Cronograma completo del Credito, ordenado por numero_cuota ascendente
        (Historia 6, Design Notes paso 1) -- RegistrarPago depende de este orden
        para encontrar cuota_actual y cascadear el excedente en la secuencia
        correcta. Un credito_id inexistente devuelve una lista vacía (nunca lanza)."""
        ...

    def get_pagos(self, credito_id: int) -> list[Pago]:
        """Todos los Pago ya registrados contra este Credito -- RegistrarPago los
        usa para calcular saldo_pendiente(cuota) restando lo ya aplicado."""
        ...

    def registrar_pago(
        self,
        pagos_nuevos: list[Pago],
        comprobantes: list[Comprobante],
        cuotas_a_eliminar: list[int],
        nuevo_estado: str | None = None,
    ) -> list[Pago]:
        """Inserta todos los Pago nuevos + sus Comprobante y elimina las
        CuotaProgramada canceladas por un abono a capital, todo en una sola
        transacción atómica (AD-2) -- o se confirma todo junto, o una excepción
        antes de este punto revierte la sesión entera sin dejar ninguna
        escritura parcial.

        `comprobantes` siempre referencian posicionalmente el PRIMER Pago de
        `pagos_nuevos` (Design Notes paso 7: un evento de pago tiene un solo
        comprobante, atado a la cuota actual) -- el repositorio asigna el
        pago_id real de ese primer Pago tras el flush, ignorando el
        pago_id=0 placeholder que trae cada Comprobante de entrada.

        `nuevo_estado` (Historia 7): cuando no es None, el estado automático del
        Credito (derivado por calcular_estado_automatico) se escribe en la MISMA
        transacción que los Pago/Comprobante/cuotas-eliminadas (AD-2) -- nunca un
        commit separado. None significa "no tocar el estado" (p.ej. el Credito ya
        está en REFINANCIADO/INACTIVO, fuera del motor automático).

        Devuelve los Pago nuevos con sus ids reales asignados por la DB, en
        el mismo orden que `pagos_nuevos`."""
        ...

    def actualizar_estado_automatico(self, credito_id: int, nuevo_estado: str) -> Credito:
        """Self-heal en lectura (Historia 7, Design Notes): escribe únicamente
        `estado` -- nunca toca estado_modificado_por_usuario_id/estado_modificado_en,
        esos son exclusivos del cambio manual (nunca los toca el motor automático).
        Usado por GET /creditos/ para refrescar el estado sin scheduler."""
        ...

    def cambiar_estado_manual(self, credito_id: int, nuevo_estado: str, usuario_id: int) -> Credito:
        """Cambio manual a REFINANCIADO/INACTIVO (FR-16) -- exclusivamente
        operador-driven. Escribe `estado` + `estado_modificado_por_usuario_id` +
        `estado_modificado_en` (auditoría, FR-23) en una sola escritura."""
        ...
