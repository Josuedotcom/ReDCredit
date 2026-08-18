import pytest

from redcredit.application.gestion_clientes import BuscarClientes, CrearCliente, EditarCliente
from redcredit.domain.entities.cliente import Cliente
from redcredit.domain.exceptions import CedulaDuplicadaError, ClienteNoEncontradoError


class FakeClienteRepository:
    """Fake en memoria: replica el contrato de SqlAlchemyClienteRepository
    (codigo server-generado, search case-insensitive) sin DB (I/O matrix a nivel use case)."""

    def __init__(self, clientes: list[Cliente] | None = None) -> None:
        self._por_id = {c.id: c for c in (clientes or [])}
        self._siguiente_id = max(self._por_id, default=0) + 1

    def get_by_id(self, cliente_id: int) -> Cliente | None:
        return self._por_id.get(cliente_id)

    def get_by_cedula(self, cedula: str) -> Cliente | None:
        for cliente in self._por_id.values():
            if cliente.cedula == cedula:
                return cliente
        return None

    def search(self, query: str) -> list[Cliente]:
        q = query.lower()
        return [
            c
            for c in self._por_id.values()
            if q in c.nombre_apellidos.lower() or q in c.cedula.lower()
        ]

    def create(self, nombre_apellidos: str, cedula: str, direccion: str, telefono: str) -> Cliente:
        cliente_id = self._siguiente_id
        self._siguiente_id += 1
        cliente = Cliente(
            id=cliente_id,
            codigo=f"CLI-{cliente_id:05d}",
            nombre_apellidos=nombre_apellidos,
            cedula=cedula,
            direccion=direccion,
            telefono=telefono,
        )
        self._por_id[cliente_id] = cliente
        return cliente

    def update(
        self, cliente_id: int, nombre_apellidos: str, cedula: str, direccion: str, telefono: str
    ) -> Cliente | None:
        existente = self._por_id.get(cliente_id)
        if existente is None:
            return None
        actualizado = Cliente(
            id=cliente_id,
            codigo=existente.codigo,
            nombre_apellidos=nombre_apellidos,
            cedula=cedula,
            direccion=direccion,
            telefono=telefono,
        )
        self._por_id[cliente_id] = actualizado
        return actualizado


CLIENTE_EXISTENTE = Cliente(
    id=1,
    codigo="CLI-00001",
    nombre_apellidos="Ana Pérez",
    cedula="001-1111111-1",
    direccion="Calle 1",
    telefono="809-555-0001",
)

OTRO_CLIENTE = Cliente(
    id=2,
    codigo="CLI-00002",
    nombre_apellidos="Bruno Gómez",
    cedula="001-2222222-2",
    direccion="Calle 2",
    telefono="809-555-0002",
)


@pytest.fixture
def repo() -> FakeClienteRepository:
    return FakeClienteRepository([CLIENTE_EXISTENTE, OTRO_CLIENTE])


# --- CrearCliente ---


def test_crear_cliente_valido_devuelve_codigo_generado(repo):
    caso_uso = CrearCliente(repo)

    cliente = caso_uso.ejecutar("Carla Ruiz", "001-3333333-3", "Calle 3", "809-555-0003")

    assert cliente.id == 3
    assert cliente.codigo == "CLI-00003"
    assert cliente.nombre_apellidos == "Carla Ruiz"
    assert cliente.cedula == "001-3333333-3"


def test_crear_cliente_con_cedula_duplicada_lanza_error(repo):
    caso_uso = CrearCliente(repo)

    with pytest.raises(CedulaDuplicadaError):
        caso_uso.ejecutar("Otro Nombre", CLIENTE_EXISTENTE.cedula, "Calle X", "809-555-9999")


# --- EditarCliente ---


def test_editar_cliente_valido_devuelve_cliente_actualizado(repo):
    caso_uso = EditarCliente(repo)

    actualizado = caso_uso.ejecutar(
        CLIENTE_EXISTENTE.id, "Ana Pérez de López", "001-1111111-1", "Calle 1 Nueva", "809-555-0099"
    )

    assert actualizado.id == CLIENTE_EXISTENTE.id
    assert actualizado.codigo == CLIENTE_EXISTENTE.codigo  # codigo es inmutable
    assert actualizado.nombre_apellidos == "Ana Pérez de López"
    assert actualizado.direccion == "Calle 1 Nueva"


def test_editar_cliente_con_su_propia_cedula_no_lanza_error(repo):
    """Un Cliente puede reenviar su propia cédula sin cambios (no colisiona consigo mismo)."""
    caso_uso = EditarCliente(repo)

    actualizado = caso_uso.ejecutar(
        CLIENTE_EXISTENTE.id,
        CLIENTE_EXISTENTE.nombre_apellidos,
        CLIENTE_EXISTENTE.cedula,
        CLIENTE_EXISTENTE.direccion,
        CLIENTE_EXISTENTE.telefono,
    )

    assert actualizado.cedula == CLIENTE_EXISTENTE.cedula


def test_editar_cliente_con_cedula_de_otro_cliente_lanza_cedula_duplicada(repo):
    caso_uso = EditarCliente(repo)

    with pytest.raises(CedulaDuplicadaError):
        caso_uso.ejecutar(
            CLIENTE_EXISTENTE.id,
            CLIENTE_EXISTENTE.nombre_apellidos,
            OTRO_CLIENTE.cedula,
            CLIENTE_EXISTENTE.direccion,
            CLIENTE_EXISTENTE.telefono,
        )


def test_editar_cliente_con_id_desconocido_lanza_cliente_no_encontrado(repo):
    caso_uso = EditarCliente(repo)

    with pytest.raises(ClienteNoEncontradoError):
        caso_uso.ejecutar(9999, "Nadie", "000-0000000-0", "Calle Z", "809-555-0000")


# --- BuscarClientes ---


def test_buscar_clientes_por_substring_parcial_sin_distinguir_mayusculas(repo):
    caso_uso = BuscarClientes(repo)

    resultados = caso_uso.ejecutar("PÉREZ".lower()[:4])  # "pére" -- parcial, minúscula

    assert any(c.id == CLIENTE_EXISTENTE.id for c in resultados)
    assert all(c.id != OTRO_CLIENTE.id for c in resultados)


def test_buscar_clientes_sin_coincidencias_devuelve_lista_vacia(repo):
    caso_uso = BuscarClientes(repo)

    resultados = caso_uso.ejecutar("no-existe-ningun-cliente-asi")

    assert resultados == []
