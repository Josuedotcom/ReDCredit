from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from redcredit.adapters.api.auth import router as auth_router
from redcredit.domain.exceptions import CredencialesInvalidasError, NoAutenticadoError

app = FastAPI(title="ReDCredit")
app.include_router(auth_router)


def _envelope(status_code: int, code: str, message: str) -> JSONResponse:
    return JSONResponse(status_code=status_code, content={"error": {"code": code, "message": message}})


@app.exception_handler(CredencialesInvalidasError)
async def _credenciales_invalidas_handler(request: Request, exc: CredencialesInvalidasError) -> JSONResponse:
    return _envelope(401, "credenciales_invalidas", "Credenciales inválidas")


@app.exception_handler(NoAutenticadoError)
async def _no_autenticado_handler(request: Request, exc: NoAutenticadoError) -> JSONResponse:
    return _envelope(401, "no_autenticado", "No autenticado")
