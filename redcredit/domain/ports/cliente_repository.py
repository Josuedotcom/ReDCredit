from typing import Protocol

from redcredit.domain.entities.cliente import Cliente


class ClienteRepository(Protocol):
    """Puerto de persistencia para Cliente. Implementado en adapters/persistence/."""

    def get_by_id(self, cliente_id: int) -> Cliente | None:
        """Devuelve el Cliente con ese id, o None si no existe."""
        ...

    def get_by_cedula(self, cedula: str) -> Cliente | None:
        """Devuelve el Cliente con esa cédula, o None si no existe.

        Usado por CrearCliente y EditarCliente (application/gestion_clientes.py)
        para validar unicidad de cédula antes de escribir.
        """
        ...

    def search(self, query: str) -> list[Cliente]:
        """Busca Clientes cuya cédula o nombre_apellidos contenga query,
        sin distinguir mayúsculas/minúsculas (substring parcial)."""
        ...

    def create(self, nombre_apellidos: str, cedula: str, direccion: str, telefono: str) -> Cliente:
        """Crea un Cliente nuevo. El codigo (CLI-{id:05d}) se genera a partir
        del id asignado por la base de datos -- nunca se recibe como input."""
        ...

    def update(
        self, cliente_id: int, nombre_apellidos: str, cedula: str, direccion: str, telefono: str
    ) -> Cliente | None:
        """Actualiza el Cliente con ese id y devuelve la entidad actualizada,
        o None si no existe ningún Cliente con ese id. El codigo nunca cambia."""
        ...
