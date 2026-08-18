from redcredit.domain.entities.credito import Credito
from redcredit.domain.exceptions import CreditoNoEncontradoError, EstadoInvalidoError
from redcredit.domain.ports.credito_repository import CreditoRepository

# Únicos valores permitidos en un cambio manual (FR-16) -- ACTIVO/ATRASADO/
# TERMINADO son exclusivos del motor automático (Historia 7, estado_credito.py)
# y nunca llegan aquí como valor válido.
_ESTADOS_MANUALES_VALIDOS = frozenset({"REFINANCIADO", "INACTIVO"})


class CambiarEstadoManual:
    """Caso de uso: cambia el estado de un Credito a REFINANCIADO o INACTIVO
    (FR-16) -- exclusivamente operador-driven, el motor automático (Historia 7)
    nunca asigna estos dos valores. Registra auditoría (quién/cuándo) sobre el
    Credito mismo (ver Design Notes: 2 campos en vez de una tabla de log,
    porque este cambio es terminal y ocurre a lo sumo una vez).
    """

    def __init__(self, credito_repositorio: CreditoRepository) -> None:
        self._credito_repositorio = credito_repositorio

    def ejecutar(self, credito_id: int, nuevo_estado: str, usuario_id: int) -> Credito:
        credito = self._credito_repositorio.get_by_id(credito_id)
        if credito is None:
            raise CreditoNoEncontradoError()
        if nuevo_estado not in _ESTADOS_MANUALES_VALIDOS:
            raise EstadoInvalidoError()
        # Terminal por proceso de negocio (Design Notes de la Historia 7): un
        # cambio manual ocurre a lo sumo una vez -- sin este guard, un segundo
        # PATCH sobrescribiría estado_modificado_por_usuario_id/_en, perdiendo
        # la auditoría del primer cambio y rompiendo la premisa de "historial
        # completo reconstruible" (FR-23) que justifica no usar una tabla de log.
        if credito.estado in _ESTADOS_MANUALES_VALIDOS:
            raise EstadoInvalidoError()

        return self._credito_repositorio.cambiar_estado_manual(credito_id, nuevo_estado, usuario_id)
