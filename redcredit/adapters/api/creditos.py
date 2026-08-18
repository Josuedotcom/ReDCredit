from datetime import date, datetime
from decimal import Decimal

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from redcredit.adapters.api.auth import get_current_usuario
from redcredit.adapters.api.clientes import get_cliente_repository
from redcredit.adapters.api.configuracion_comision import get_configuracion_comision_repository
from redcredit.adapters.persistence.credito_repository import SqlAlchemyCreditoRepository
from redcredit.adapters.persistence.db import get_db
from redcredit.application.gestion_creditos import CrearCredito
from redcredit.domain.entities.credito import Credito
from redcredit.domain.entities.usuario import Usuario
from redcredit.domain.exceptions import ClienteNoEncontradoError
from redcredit.domain.ports.cliente_repository import ClienteRepository
from redcredit.domain.ports.configuracion_comision_repository import ConfiguracionComisionRepository
from redcredit.domain.ports.credito_repository import CreditoRepository

router = APIRouter(prefix="/creditos", tags=["creditos"])


class CreditoCreateRequest(BaseModel):
    cliente_id: int
    # gt=0, max_digits=12/decimal_places=2 refleja Numeric(12, 2) en la DB
    # (adapters/persistence/models.py: CreditoModel.monto_prestado).
    monto_prestado: Decimal = Field(gt=0, max_digits=12, decimal_places=2)
    # Rango [0, 100] con decimal_places=2 -- mismo patrón que Story 3
    # (ConfiguracionComisionCreateRequest), refleja Numeric(5, 2) en la DB.
    tasa_interes: Decimal = Field(ge=0, le=100, max_digits=5, decimal_places=2)
    tasa_cobros_admin: Decimal = Field(ge=0, le=100, max_digits=5, decimal_places=2)
    # Límites superiores defensivos -- ningún crédito real de este negocio se
    # acerca a 360 cuotas (30 años mensuales) ni a 90 días de gracia.
    cuotas: int = Field(ge=1, le=360)
    pct_mora: Decimal = Field(ge=0, le=100, max_digits=5, decimal_places=2)
    dias_gracia: int = Field(ge=0, le=90)


class CreditoResponse(BaseModel):
    id: int
    cliente_id: int
    fecha_credito: date
    modalidad: str
    monto_prestado: Decimal
    tasa_interes: Decimal
    tasa_cobros_admin: Decimal
    cuotas: int
    valor_cuota: Decimal
    pct_mora: Decimal
    dias_gracia: int
    estado: str
    credito_anterior_id: int | None
    pct_seguro_aplicado: Decimal
    pct_gestion_cupo_aplicado: Decimal
    pct_gestion_admin_aplicado: Decimal
    creado_por_usuario_id: int
    creado_en: datetime


def _a_response(credito: Credito) -> CreditoResponse:
    return CreditoResponse(
        id=credito.id,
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
        creado_en=credito.creado_en,
    )


def get_credito_repository(db: Session = Depends(get_db)) -> CreditoRepository:
    return SqlAlchemyCreditoRepository(db)


@router.post("/", response_model=CreditoResponse, status_code=201)
def crear_credito(
    datos: CreditoCreateRequest,
    credito_repo: CreditoRepository = Depends(get_credito_repository),
    cliente_repo: ClienteRepository = Depends(get_cliente_repository),
    comision_repo: ConfiguracionComisionRepository = Depends(get_configuracion_comision_repository),
    usuario: Usuario = Depends(get_current_usuario),
) -> CreditoResponse:
    caso_uso = CrearCredito(credito_repo, cliente_repo, comision_repo)
    # ClienteNoEncontradoError / ConfiguracionComisionNoEncontradaError se propagan
    # tal cual -- ya tienen exception handlers centrales en main.py (Story 2/3),
    # ninguno nuevo hace falta aquí. creado_por_usuario_id sale del Usuario
    # autenticado, nunca del body (PRD FR-23).
    credito = caso_uso.ejecutar(
        datos.cliente_id,
        datos.monto_prestado,
        datos.tasa_interes,
        datos.tasa_cobros_admin,
        datos.cuotas,
        datos.pct_mora,
        datos.dias_gracia,
        usuario.id,
    )
    return _a_response(credito)


@router.get("/", response_model=list[CreditoResponse])
def listar_creditos_de_cliente(
    cliente_id: int,
    credito_repo: CreditoRepository = Depends(get_credito_repository),
    cliente_repo: ClienteRepository = Depends(get_cliente_repository),
    usuario: Usuario = Depends(get_current_usuario),
) -> list[CreditoResponse]:
    """Historial completo de Creditos de un Cliente (PRD FR-4) -- prometido en
    la Historia 2, entregado acá porque Credito recién existe desde esta historia."""
    if cliente_repo.get_by_id(cliente_id) is None:
        raise ClienteNoEncontradoError()
    return [_a_response(credito) for credito in credito_repo.list_by_cliente(cliente_id)]
