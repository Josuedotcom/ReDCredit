from datetime import date
from decimal import Decimal
from typing import Annotated

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field

from redcredit.adapters.api.auth import get_current_usuario
from redcredit.adapters.api.creditos import get_credito_repository
from redcredit.application.gestion_pagos import RegistrarPago
from redcredit.domain.entities.pago import Pago
from redcredit.domain.entities.usuario import Usuario
from redcredit.domain.ports.credito_repository import CreditoRepository

router = APIRouter(prefix="/creditos/{credito_id}/pagos", tags=["pagos"])


class PagoCreateRequest(BaseModel):
    # gt=0, max_digits=12/decimal_places=2 refleja Numeric(12, 2) en la DB
    # (adapters/persistence/models.py: PagoModel.monto_total).
    monto_total: Decimal = Field(gt=0, max_digits=12, decimal_places=2)
    # Redirige el excedente a cancelar cuotas finales completas en vez de
    # cascadear cuota por cuota (Design Notes paso 6) -- nunca un tercer
    # comportamiento.
    abono_a_capital: bool = False
    # Rutas relativas que el cliente ya escribió en su propio disco (AD-8) --
    # nunca un archivo subido; máximo 1-2 rutas por pago (I/O Matrix).
    # min_length=1/max_length=255 por ruta refleja ComprobanteModel.ruta_archivo
    # (String(255)) y rechaza strings vacíos antes de llegar a la DB.
    rutas_comprobante: list[Annotated[str, Field(min_length=1, max_length=255)]] = Field(
        default_factory=list, max_length=2
    )
    # Opcional: por defecto hoy, igual que fecha_credito en Historia 4 --
    # inyectable para poder testear determinísticamente el cálculo de mora.
    fecha_abono: date | None = None


class PagoResponse(BaseModel):
    id: int
    credito_id: int
    cuota_programada_id: int
    fecha_abono: date
    monto_total: Decimal
    monto_mora_aplicado: Decimal
    monto_cuota_aplicado: Decimal
    monto_capital_aplicado: Decimal
    usuario_id: int


def _a_response(pago: Pago) -> PagoResponse:
    return PagoResponse(
        id=pago.id,
        credito_id=pago.credito_id,
        cuota_programada_id=pago.cuota_programada_id,
        fecha_abono=pago.fecha_abono,
        monto_total=pago.monto_total,
        monto_mora_aplicado=pago.monto_mora_aplicado,
        monto_cuota_aplicado=pago.monto_cuota_aplicado,
        monto_capital_aplicado=pago.monto_capital_aplicado,
        usuario_id=pago.usuario_id,
    )


@router.post("/", response_model=list[PagoResponse], status_code=201)
def registrar_pago(
    credito_id: int,
    datos: PagoCreateRequest,
    credito_repo: CreditoRepository = Depends(get_credito_repository),
    usuario: Usuario = Depends(get_current_usuario),
) -> list[PagoResponse]:
    caso_uso = RegistrarPago(credito_repo)
    # PagoExcedeSaldoTotalError / CreditoYaPagadoError se propagan tal cual --
    # tienen exception handlers centrales en main.py (422), mismo patrón que
    # Historia 2/3. usuario_id sale del Usuario autenticado, nunca del body
    # (PRD FR-23).
    pagos = caso_uso.ejecutar(
        credito_id,
        datos.monto_total,
        usuario.id,
        abono_a_capital=datos.abono_a_capital,
        rutas_comprobante=datos.rutas_comprobante,
        fecha_abono=datos.fecha_abono,
    )
    return [_a_response(pago) for pago in pagos]
