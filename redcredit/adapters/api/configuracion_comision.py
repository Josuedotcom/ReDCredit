from datetime import datetime
from decimal import Decimal

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from redcredit.adapters.api.auth import get_current_usuario
from redcredit.adapters.persistence.configuracion_comision_repository import (
    SqlAlchemyConfiguracionComisionRepository,
)
from redcredit.adapters.persistence.db import get_db
from redcredit.application.gestion_configuracion_comision import CrearConfiguracionComision
from redcredit.domain.entities.configuracion_comision import ConfiguracionComision
from redcredit.domain.entities.usuario import Usuario
from redcredit.domain.exceptions import ConfiguracionComisionNoEncontradaError
from redcredit.domain.ports.configuracion_comision_repository import ConfiguracionComisionRepository

router = APIRouter(prefix="/configuracion-comision", tags=["configuracion-comision"])


class ConfiguracionComisionCreateRequest(BaseModel):
    # Rango [0, 100] por campo -- 422 vía RequestValidationError (handler central
    # en main.py). La suma == 100 es una regla de negocio que Pydantic no puede
    # expresar entre campos, se valida en CrearConfiguracionComision (ComisionInvalidaError).
    # max_digits=5/decimal_places=2 refleja la columna Numeric(5, 2) en la DB --
    # sin esto, valores como 33.334/33.333/33.333 suman exactamente 100 aquí pero
    # cada uno se trunca a 33.33 al persistir, dejando la fila guardada en 99.99.
    pct_seguro: Decimal = Field(ge=0, le=100, max_digits=5, decimal_places=2)
    pct_gestion_cupo: Decimal = Field(ge=0, le=100, max_digits=5, decimal_places=2)
    pct_gestion_admin: Decimal = Field(ge=0, le=100, max_digits=5, decimal_places=2)


class ConfiguracionComisionResponse(BaseModel):
    id: int
    pct_seguro: Decimal
    pct_gestion_cupo: Decimal
    pct_gestion_admin: Decimal
    vigente_desde: datetime
    activo: bool
    creado_por_usuario_id: int


def _a_response(configuracion: ConfiguracionComision) -> ConfiguracionComisionResponse:
    return ConfiguracionComisionResponse(
        id=configuracion.id,
        pct_seguro=configuracion.pct_seguro,
        pct_gestion_cupo=configuracion.pct_gestion_cupo,
        pct_gestion_admin=configuracion.pct_gestion_admin,
        vigente_desde=configuracion.vigente_desde,
        activo=configuracion.activo,
        creado_por_usuario_id=configuracion.creado_por_usuario_id,
    )


def get_configuracion_comision_repository(
    db: Session = Depends(get_db),
) -> ConfiguracionComisionRepository:
    return SqlAlchemyConfiguracionComisionRepository(db)


@router.post("/", response_model=ConfiguracionComisionResponse, status_code=201)
def crear_configuracion_comision(
    datos: ConfiguracionComisionCreateRequest,
    repo: ConfiguracionComisionRepository = Depends(get_configuracion_comision_repository),
    usuario: Usuario = Depends(get_current_usuario),
) -> ConfiguracionComisionResponse:
    caso_uso = CrearConfiguracionComision(repo)
    # ComisionInvalidaError se propaga tal cual -- el exception handler central
    # en main.py la traduce al envelope {error: {code, message}} (AD-7).
    # creado_por_usuario_id sale del Usuario autenticado, nunca del body (PRD FR-23).
    configuracion = caso_uso.ejecutar(
        datos.pct_seguro, datos.pct_gestion_cupo, datos.pct_gestion_admin, usuario.id
    )
    return _a_response(configuracion)


@router.get("/", response_model=ConfiguracionComisionResponse)
def obtener_configuracion_comision(
    repo: ConfiguracionComisionRepository = Depends(get_configuracion_comision_repository),
    usuario: Usuario = Depends(get_current_usuario),
) -> ConfiguracionComisionResponse:
    configuracion = repo.get_vigente()
    if configuracion is None:
        # ConfiguracionComisionNoEncontradaError se propaga tal cual -- el exception
        # handler central en main.py la traduce al envelope {error: {code, message}}
        # (AD-7), igual que ComisionInvalidaError/ClienteNoEncontradoError.
        raise ConfiguracionComisionNoEncontradaError()
    return _a_response(configuracion)
