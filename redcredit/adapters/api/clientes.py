from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from redcredit.adapters.api.auth import get_current_usuario
from redcredit.adapters.persistence.cliente_repository import SqlAlchemyClienteRepository
from redcredit.adapters.persistence.db import get_db
from redcredit.application.gestion_clientes import BuscarClientes, CrearCliente, EditarCliente
from redcredit.domain.entities.cliente import Cliente
from redcredit.domain.entities.usuario import Usuario
from redcredit.domain.ports.cliente_repository import ClienteRepository

router = APIRouter(prefix="/clientes", tags=["clientes"])


class ClienteCreateRequest(BaseModel):
    # Límites alineados con ClienteModel (adapters/persistence/models.py) --
    # rechazan vacíos/oversized aquí (422) en vez de dejar que la DB falle.
    nombre_apellidos: str = Field(min_length=1, max_length=160)
    cedula: str = Field(min_length=1, max_length=20)
    direccion: str = Field(min_length=1, max_length=255)
    telefono: str = Field(min_length=1, max_length=30)


class ClienteEditRequest(BaseModel):
    """Sin campo codigo -- es server-generado y nunca se acepta como input de edición."""

    # Mismos límites que ClienteCreateRequest -- ver comentario arriba.
    nombre_apellidos: str = Field(min_length=1, max_length=160)
    cedula: str = Field(min_length=1, max_length=20)
    direccion: str = Field(min_length=1, max_length=255)
    telefono: str = Field(min_length=1, max_length=30)


class ClienteResponse(BaseModel):
    id: int
    codigo: str
    nombre_apellidos: str
    cedula: str
    direccion: str
    telefono: str


def _a_response(cliente: Cliente) -> ClienteResponse:
    return ClienteResponse(
        id=cliente.id,
        codigo=cliente.codigo,
        nombre_apellidos=cliente.nombre_apellidos,
        cedula=cliente.cedula,
        direccion=cliente.direccion,
        telefono=cliente.telefono,
    )


def get_cliente_repository(db: Session = Depends(get_db)) -> ClienteRepository:
    return SqlAlchemyClienteRepository(db)


@router.post("/", response_model=ClienteResponse, status_code=201)
def crear_cliente(
    datos: ClienteCreateRequest,
    repo: ClienteRepository = Depends(get_cliente_repository),
    usuario: Usuario = Depends(get_current_usuario),
) -> ClienteResponse:
    caso_uso = CrearCliente(repo)
    # CedulaDuplicadaError se propaga tal cual -- el exception handler central
    # en main.py la traduce al envelope {error: {code, message}} (AD-7).
    cliente = caso_uso.ejecutar(datos.nombre_apellidos, datos.cedula, datos.direccion, datos.telefono)
    return _a_response(cliente)


@router.put("/{cliente_id}", response_model=ClienteResponse)
def editar_cliente(
    cliente_id: int,
    datos: ClienteEditRequest,
    repo: ClienteRepository = Depends(get_cliente_repository),
    usuario: Usuario = Depends(get_current_usuario),
) -> ClienteResponse:
    caso_uso = EditarCliente(repo)
    # ClienteNoEncontradoError / CedulaDuplicadaError se propagan tal cual --
    # traducidas por los exception handlers centrales en main.py.
    cliente = caso_uso.ejecutar(
        cliente_id, datos.nombre_apellidos, datos.cedula, datos.direccion, datos.telefono
    )
    return _a_response(cliente)


@router.get("/", response_model=list[ClienteResponse])
def buscar_clientes(
    q: str = Query(default=""),
    repo: ClienteRepository = Depends(get_cliente_repository),
    usuario: Usuario = Depends(get_current_usuario),
) -> list[ClienteResponse]:
    caso_uso = BuscarClientes(repo)
    clientes = caso_uso.ejecutar(q)
    return [_a_response(c) for c in clientes]
