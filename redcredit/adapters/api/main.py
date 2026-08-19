import os

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from redcredit.adapters.api.auth import router as auth_router
from redcredit.adapters.api.clientes import router as clientes_router
from redcredit.adapters.api.configuracion_comision import router as configuracion_comision_router
from redcredit.adapters.api.creditos import router as creditos_router
from redcredit.adapters.api.extractos import router as extractos_router
from redcredit.adapters.api.pagos import router as pagos_router
from redcredit.adapters.api.tablero import router as tablero_router
from redcredit.domain.exceptions import (
    CedulaDuplicadaError,
    ClienteNoEncontradoError,
    ComisionInvalidaError,
    ConfiguracionComisionNoEncontradaError,
    CredencialesInvalidasError,
    CreditoNoEncontradoError,
    CreditoYaPagadoError,
    EstadoInvalidoError,
    FormatoExtractoInvalidoError,
    NoAutenticadoError,
    PagoExcedeSaldoTotalError,
)

app = FastAPI(title="ReDCredit")

# Sin CORS en producción (frontend y backend en el mismo origen de Render);
# habilitado solo para el(los) origen(es) de desarrollo de Vite (ver
# ARCHITECTURE-SPINE.md > Consistency Conventions > CORS). Configurable via
# CORS_ALLOWED_ORIGINS (lista separada por comas) para que un futuro origen
# de deploy nunca requiera un cambio de código; sin la variable, cae a los
# dos orígenes de desarrollo de hoy. En producción, mientras el origen real
# no esté en esta lista, un request cross-origin sigue bloqueado.
_default_cors_origins = "http://localhost:5173,http://127.0.0.1:5173"
_cors_allowed_origins = [
    origin.strip()
    for origin in os.environ.get("CORS_ALLOWED_ORIGINS", _default_cors_origins).split(",")
    if origin.strip()
]

app.add_middleware(
    CORSMiddleware,
    allow_origins=_cors_allowed_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth_router)
app.include_router(clientes_router)
app.include_router(configuracion_comision_router)
app.include_router(creditos_router)
app.include_router(pagos_router)
app.include_router(extractos_router)
app.include_router(tablero_router)


def _envelope(status_code: int, code: str, message: str) -> JSONResponse:
    return JSONResponse(status_code=status_code, content={"error": {"code": code, "message": message}})


@app.exception_handler(CredencialesInvalidasError)
async def _credenciales_invalidas_handler(request: Request, exc: CredencialesInvalidasError) -> JSONResponse:
    return _envelope(401, "credenciales_invalidas", "Credenciales inválidas")


@app.exception_handler(NoAutenticadoError)
async def _no_autenticado_handler(request: Request, exc: NoAutenticadoError) -> JSONResponse:
    return _envelope(401, "no_autenticado", "No autenticado")


@app.exception_handler(CedulaDuplicadaError)
async def _cedula_duplicada_handler(request: Request, exc: CedulaDuplicadaError) -> JSONResponse:
    return _envelope(409, "cedula_duplicada", "Ya existe un cliente con esa cédula")


@app.exception_handler(ClienteNoEncontradoError)
async def _cliente_no_encontrado_handler(request: Request, exc: ClienteNoEncontradoError) -> JSONResponse:
    return _envelope(404, "cliente_no_encontrado", "Cliente no encontrado")


@app.exception_handler(ComisionInvalidaError)
async def _comision_invalida_handler(request: Request, exc: ComisionInvalidaError) -> JSONResponse:
    return _envelope(422, "comision_invalida", "Los porcentajes de comisión deben sumar exactamente 100")


@app.exception_handler(ConfiguracionComisionNoEncontradaError)
async def _configuracion_comision_no_encontrada_handler(
    request: Request, exc: ConfiguracionComisionNoEncontradaError
) -> JSONResponse:
    return _envelope(404, "configuracion_no_encontrada", "Todavía no hay una configuración de comisión")


@app.exception_handler(PagoExcedeSaldoTotalError)
async def _pago_excede_saldo_total_handler(request: Request, exc: PagoExcedeSaldoTotalError) -> JSONResponse:
    return _envelope(422, "pago_excede_saldo_total", "El monto del pago excede el saldo total pendiente del crédito")


@app.exception_handler(CreditoYaPagadoError)
async def _credito_ya_pagado_handler(request: Request, exc: CreditoYaPagadoError) -> JSONResponse:
    return _envelope(422, "credito_ya_pagado", "El crédito ya está completamente pagado")


@app.exception_handler(CreditoNoEncontradoError)
async def _credito_no_encontrado_handler(request: Request, exc: CreditoNoEncontradoError) -> JSONResponse:
    return _envelope(422, "credito_no_encontrado", "Crédito no encontrado")


@app.exception_handler(EstadoInvalidoError)
async def _estado_invalido_handler(request: Request, exc: EstadoInvalidoError) -> JSONResponse:
    return _envelope(422, "estado_invalido", "El nuevo estado debe ser REFINANCIADO o INACTIVO")


@app.exception_handler(FormatoExtractoInvalidoError)
async def _formato_extracto_invalido_handler(request: Request, exc: FormatoExtractoInvalidoError) -> JSONResponse:
    return _envelope(422, "formato_extracto_invalido", "El formato debe ser pdf, excel o captura")


@app.exception_handler(RequestValidationError)
async def _validacion_invalida_handler(request: Request, exc: RequestValidationError) -> JSONResponse:
    # Cross-cutting: protege TODAS las rutas (Story 1 y esta historia), no solo /clientes.
    # Nunca dejamos que el body por defecto de FastAPI (fuera del envelope) llegue al cliente.
    return _envelope(422, "validacion_invalida", "Datos de entrada inválidos")


@app.exception_handler(Exception)
async def _error_interno_handler(request: Request, exc: Exception) -> JSONResponse:
    # Red de seguridad final: cualquier excepción no manejada explícitamente
    # se traduce al envelope sin filtrar el mensaje/stack trace original al cliente.
    return _envelope(500, "error_interno", "Error interno del servidor")
