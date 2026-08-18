from redcredit.domain.entities.cliente import Cliente
from redcredit.domain.exceptions import CedulaDuplicadaError, ClienteNoEncontradoError
from redcredit.domain.ports.cliente_repository import ClienteRepository


class CrearCliente:
    """Caso de uso: crea un Cliente nuevo, validando unicidad de cédula."""

    def __init__(self, repositorio: ClienteRepository) -> None:
        self._repositorio = repositorio

    def ejecutar(self, nombre_apellidos: str, cedula: str, direccion: str, telefono: str) -> Cliente:
        if self._repositorio.get_by_cedula(cedula) is not None:
            raise CedulaDuplicadaError()

        return self._repositorio.create(nombre_apellidos, cedula, direccion, telefono)


class EditarCliente:
    """Caso de uso: edita un Cliente existente.

    codigo nunca se recibe como input -- es inmutable tras la creación.
    """

    def __init__(self, repositorio: ClienteRepository) -> None:
        self._repositorio = repositorio

    def ejecutar(
        self, cliente_id: int, nombre_apellidos: str, cedula: str, direccion: str, telefono: str
    ) -> Cliente:
        if self._repositorio.get_by_id(cliente_id) is None:
            raise ClienteNoEncontradoError()

        # La unicidad de cédula excluye el propio registro: un Cliente puede
        # "colisionar" consigo mismo si no cambió su cédula.
        duplicado = self._repositorio.get_by_cedula(cedula)
        if duplicado is not None and duplicado.id != cliente_id:
            raise CedulaDuplicadaError()

        actualizado = self._repositorio.update(cliente_id, nombre_apellidos, cedula, direccion, telefono)
        if actualizado is None:
            # No debería ocurrir -- ya confirmamos existencia arriba -- pero un
            # assert se elimina con `python -O`, así que esto es un guard explícito.
            raise ClienteNoEncontradoError()
        return actualizado


class BuscarClientes:
    """Caso de uso: busca Clientes por substring parcial, sin distinguir mayúsculas/minúsculas."""

    def __init__(self, repositorio: ClienteRepository) -> None:
        self._repositorio = repositorio

    def ejecutar(self, query: str) -> list[Cliente]:
        return self._repositorio.search(query)
