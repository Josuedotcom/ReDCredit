from datetime import date, datetime, timedelta
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient

from redcredit.adapters.api.auth import get_usuario_repository
from redcredit.adapters.api.clientes import get_cliente_repository
from redcredit.adapters.api.main import app
from redcredit.adapters.api.tablero import get_credito_repository
from redcredit.adapters.auth.jwt import crear_token
from redcredit.domain.entities.cliente import Cliente
from redcredit.domain.entities.credito import Credito
from redcredit.domain.entities.cuota_programada import CuotaProgramada
from redcredit.domain.entities.pago import Pago
from redcredit.domain.entities.usuario import Usuario

USUARIO = Usuario(id=1, nombre="Ana", login="ana", password_hash="hash-de-correcta")

HOY = date.today()


def _credito(
    id: int,
    estado: str,
    *,
    fecha_credito: date = HOY,
    monto_prestado: Decimal = Decimal("10000.00"),
    valor_cuota: Decimal = Decimal("3500.00"),
    cuotas: int = 3,
    dias_gracia: int = 5,
) -> Credito:
    return Credito(
        id=id,
        cliente_id=1,
        fecha_credito=fecha_credito,
        modalidad="Mensual",
        monto_prestado=monto_prestado,
        tasa_interes=Decimal("3.00"),
        tasa_cobros_admin=Decimal("2.00"),
        cuotas=cuotas,
        valor_cuota=valor_cuota,
        pct_mora=Decimal("1.00"),
        dias_gracia=dias_gracia,
        estado=estado,
        credito_anterior_id=None,
        pct_seguro_aplicado=Decimal("3.00"),
        pct_gestion_cupo_aplicado=Decimal("58.00"),
        pct_gestion_admin_aplicado=Decimal("39.00"),
        creado_por_usuario_id=1,
        creado_en=datetime.min,
    )


class FakeUsuarioRepository:
    def __init__(self, usuarios: list[Usuario]) -> None:
        self._por_id = {u.id: u for u in usuarios}

    def get_by_login(self, login: str) -> Usuario | None:
        return next((u for u in self._por_id.values() if u.login == login), None)

    def get_by_id(self, usuario_id: int) -> Usuario | None:
        return self._por_id.get(usuario_id)

    def create(self, nombre: str, login: str, password_hash: str) -> Usuario:
        raise NotImplementedError


class FakeCreditoRepository:
    """Solo lo que ObtenerTablero necesita de CreditoRepository (Historia 9) --
    sin `actualizar_estado_automatico`/`cambiar_estado_manual` a propósito: si
    el endpoint alguna vez intentara escribir de vuelta, el fake dispararía
    AttributeError en vez de esconder el bug (Boundaries & Constraints: nunca
    escribe, a diferencia del self-heal de Historia 7)."""

    def __init__(
        self,
        creditos: list[Credito],
        cronogramas: dict[int, list[CuotaProgramada]] | None = None,
        pagos: dict[int, list[Pago]] | None = None,
    ) -> None:
        self._creditos = creditos
        self._cronogramas = cronogramas or {}
        self._pagos = pagos or {}

    def list_all(self) -> list[Credito]:
        return list(self._creditos)

    def get_cronograma(self, credito_id: int) -> list[CuotaProgramada]:
        return self._cronogramas.get(credito_id, [])

    def get_pagos(self, credito_id: int) -> list[Pago]:
        return self._pagos.get(credito_id, [])


class FakeClienteRepository:
    """Solo `get_by_id` -- lo único que el join de `cliente_nombre` de
    `GET /tablero/proximas-cuotas` necesita (Code Map)."""

    def __init__(self, clientes: list[Cliente]) -> None:
        self._por_id = {c.id: c for c in clientes}

    def get_by_id(self, cliente_id: int) -> Cliente | None:
        return self._por_id.get(cliente_id)

    def get_by_cedula(self, cedula: str) -> Cliente | None:
        raise NotImplementedError

    def search(self, query: str) -> list[Cliente]:
        raise NotImplementedError

    def create(self, nombre_apellidos: str, cedula: str, direccion: str, telefono: str) -> Cliente:
        raise NotImplementedError

    def update(self, cliente_id: int, nombre_apellidos: str, cedula: str, direccion: str, telefono: str) -> Cliente | None:
        raise NotImplementedError


@pytest.fixture
def token() -> str:
    return crear_token(USUARIO.id)


@pytest.fixture
def auth_headers(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


def _client(
    credito_repo: FakeCreditoRepository, cliente_repo: FakeClienteRepository | None = None
) -> TestClient:
    app.dependency_overrides[get_usuario_repository] = lambda: FakeUsuarioRepository([USUARIO])
    app.dependency_overrides[get_credito_repository] = lambda: credito_repo
    app.dependency_overrides[get_cliente_repository] = lambda: cliente_repo or FakeClienteRepository([])
    return TestClient(app)


# --- Portafolio vacío (I/O Matrix) ---


def test_obtener_tablero_con_portafolio_vacio_devuelve_200_con_todo_en_cero(auth_headers):
    client = _client(FakeCreditoRepository([]))
    try:
        respuesta = client.get("/tablero/", headers=auth_headers)
    finally:
        app.dependency_overrides.clear()

    assert respuesta.status_code == 200
    cuerpo = respuesta.json()
    assert cuerpo["cartera_activa"] == "0.00"
    assert cuerpo["cartera_en_mora_monto"] == "0.00"
    assert cuerpo["cartera_en_mora_pct"] == "0.00"
    assert cuerpo["dias_promedio_atraso"] == "0.00"
    assert cuerpo["proximos_vencimientos_7_dias"] == 0
    assert cuerpo["proximos_vencimientos_30_dias"] == 0
    assert cuerpo["ganancias_mes_actual"] == "0.00"
    assert cuerpo["ganancias_acumulado"] == "0.00"
    assert cuerpo["desembolsado_mes_actual"] == "0.00"
    assert cuerpo["tasa_recuperacion"] == "0.00"
    assert cuerpo["creditos_por_estado"] == {
        "ACTIVO": 0,
        "ATRASADO": 0,
        "TERMINADO": 0,
        "REFINANCIADO": 0,
        "INACTIVO": 0,
    }


# --- Dinero como string en el límite HTTP/JSON (AD-5, Code Map) ---


def test_dinero_se_serializa_como_string_nunca_number(auth_headers):
    credito = _credito(1, "ACTIVO", monto_prestado=Decimal("10000.00"))
    cuota = CuotaProgramada(
        id=1, credito_id=1, numero_cuota=1, fecha_vencimiento=HOY + timedelta(days=60), monto_esperado=Decimal("3500.00")
    )
    client = _client(FakeCreditoRepository([credito], cronogramas={1: [cuota]}))
    try:
        respuesta = client.get("/tablero/", headers=auth_headers)
    finally:
        app.dependency_overrides.clear()

    assert respuesta.status_code == 200
    cuerpo = respuesta.json()
    for campo in (
        "cartera_activa",
        "cartera_en_mora_monto",
        "cartera_en_mora_pct",
        "dias_promedio_atraso",
        "ganancias_mes_actual",
        "ganancias_acumulado",
        "desembolsado_mes_actual",
        "tasa_recuperacion",
    ):
        assert isinstance(cuerpo[campo], str), f"{campo} debería ser string, no {type(cuerpo[campo])}"
    assert cuerpo["cartera_activa"] == "3500.00"


# --- Estado obsoleto en DB se recalcula en vivo (Acceptance Criteria) ---


def test_estado_guardado_obsoleto_se_recalcula_en_vivo_sin_escribir_nada(auth_headers):
    # estado="ACTIVO" en la DB, pero la única cuota ya superó el límite de
    # gracia -- el endpoint debe contarlo como ATRASADO sin escribir nada de
    # vuelta (FakeCreditoRepository ni siquiera implementa el método de
    # escritura, ver su docstring).
    credito = _credito(1, "ACTIVO", dias_gracia=5)
    cuota = CuotaProgramada(
        id=1, credito_id=1, numero_cuota=1, fecha_vencimiento=HOY - timedelta(days=10), monto_esperado=Decimal("3500.00")
    )
    client = _client(FakeCreditoRepository([credito], cronogramas={1: [cuota]}))
    try:
        respuesta = client.get("/tablero/", headers=auth_headers)
    finally:
        app.dependency_overrides.clear()

    assert respuesta.status_code == 200
    cuerpo = respuesta.json()
    assert cuerpo["creditos_por_estado"]["ATRASADO"] == 1
    assert cuerpo["creditos_por_estado"]["ACTIVO"] == 0
    assert cuerpo["cartera_en_mora_monto"] == "3500.00"


# --- REFINANCIADO respetado (Acceptance Criteria) ---


def test_refinanciado_se_excluye_de_cartera_activa(auth_headers):
    credito = _credito(1, "REFINANCIADO")
    client = _client(FakeCreditoRepository([credito]))
    try:
        respuesta = client.get("/tablero/", headers=auth_headers)
    finally:
        app.dependency_overrides.clear()

    assert respuesta.status_code == 200
    cuerpo = respuesta.json()
    assert cuerpo["creditos_por_estado"]["REFINANCIADO"] == 1
    assert cuerpo["cartera_activa"] == "0.00"


# --- Ganancias mes actual vs acumulado (Acceptance Criteria) ---


def test_ganancias_mes_actual_y_acumulado_distinguen_el_periodo(auth_headers):
    del_mes = _credito(1, "ACTIVO", fecha_credito=HOY, monto_prestado=Decimal("10000.00"), valor_cuota=Decimal("3600.00"), cuotas=3)
    mes_pasado = date(HOY.year - 1, 12, 1) if HOY.month == 1 else date(HOY.year, HOY.month - 1, 1)
    de_otro_mes = _credito(
        2, "ACTIVO", fecha_credito=mes_pasado, monto_prestado=Decimal("10000.00"), valor_cuota=Decimal("3700.00"), cuotas=3
    )
    client = _client(FakeCreditoRepository([del_mes, de_otro_mes]))
    try:
        respuesta = client.get("/tablero/", headers=auth_headers)
    finally:
        app.dependency_overrides.clear()

    assert respuesta.status_code == 200
    cuerpo = respuesta.json()
    ganancia_del_mes = Decimal("3600.00") * 3 - Decimal("10000.00")
    ganancia_otro_mes = Decimal("3700.00") * 3 - Decimal("10000.00")
    assert Decimal(cuerpo["ganancias_mes_actual"]) == ganancia_del_mes
    assert Decimal(cuerpo["ganancias_acumulado"]) == ganancia_del_mes + ganancia_otro_mes


# --- Sin token (I/O Matrix) ---


def test_obtener_tablero_sin_token_devuelve_401():
    client = _client(FakeCreditoRepository([]))
    try:
        respuesta = client.get("/tablero/")
    finally:
        app.dependency_overrides.clear()

    assert respuesta.status_code == 401
    assert respuesta.json() == {"error": {"code": "no_autenticado", "message": "No autenticado"}}


# --- GET /tablero/proximas-cuotas (Historia 11) ---


def _cliente(id: int, nombre: str) -> Cliente:
    return Cliente(id=id, codigo=f"CLI-{id:05d}", nombre_apellidos=nombre, cedula=str(id), direccion="", telefono="")


def test_proximas_cuotas_con_portafolio_vacio_devuelve_200_con_lista_vacia(auth_headers):
    client = _client(FakeCreditoRepository([]))
    try:
        respuesta = client.get("/tablero/proximas-cuotas", headers=auth_headers)
    finally:
        app.dependency_overrides.clear()

    assert respuesta.status_code == 200
    assert respuesta.json() == []


def test_proximas_cuotas_sin_token_devuelve_401():
    client = _client(FakeCreditoRepository([]))
    try:
        respuesta = client.get("/tablero/proximas-cuotas")
    finally:
        app.dependency_overrides.clear()

    assert respuesta.status_code == 401


def test_proximas_cuotas_mezcla_atrasada_y_proxima_nunca_se_solapan(auth_headers):
    atrasado = _credito(1, "ATRASADO", dias_gracia=5, cuotas=1, valor_cuota=Decimal("610000.00"))
    cuota_atrasada = CuotaProgramada(
        id=1, credito_id=1, numero_cuota=1, fecha_vencimiento=HOY - timedelta(days=10), monto_esperado=Decimal("610000.00")
    )
    proximo = _credito(2, "ACTIVO", cuotas=1, valor_cuota=Decimal("350000.00"))
    cuota_proxima = CuotaProgramada(
        id=2, credito_id=2, numero_cuota=1, fecha_vencimiento=HOY + timedelta(days=3), monto_esperado=Decimal("350000.00")
    )
    credito_repo = FakeCreditoRepository(
        [atrasado, proximo], cronogramas={1: [cuota_atrasada], 2: [cuota_proxima]}
    )
    cliente_repo = FakeClienteRepository([_cliente(1, "Carlos Ramírez")])
    client = _client(credito_repo, cliente_repo)
    try:
        respuesta = client.get("/tablero/proximas-cuotas", headers=auth_headers)
    finally:
        app.dependency_overrides.clear()

    assert respuesta.status_code == 200
    cuerpo = respuesta.json()
    assert len(cuerpo) == 2

    fila_atrasada = next(f for f in cuerpo if f["credito_id"] == 1)
    assert fila_atrasada["atrasada"] is True
    assert fila_atrasada["dias"] == 5
    assert fila_atrasada["cliente_id"] == 1
    assert fila_atrasada["cliente_nombre"] == "Carlos Ramírez"
    # Sin `pagos` en FakeCreditoRepository (ninguno registrado para el
    # crédito 1) -- saldo pendiente == monto_esperado original numéricamente
    # acá, así que esto NO prueba que monto_esperado sea el saldo (en vez del
    # valor de cara); ese caso (pago parcial reduciendo lo que se muestra) lo
    # cubre test_fila_atrasada_usa_saldo_pendiente_no_monto_esperado_original
    # en tests/domain/test_tablero.py.
    assert fila_atrasada["monto_esperado"] == "610000.00"
    assert isinstance(fila_atrasada["monto_esperado"], str)

    fila_proxima = next(f for f in cuerpo if f["credito_id"] == 2)
    assert fila_proxima["atrasada"] is False
    assert fila_proxima["dias"] == 3
    # cliente_id=1 en _credito por defecto -- ningún Cliente registrado con
    # ese id en este fake repo aparte del de arriba, así que si el crédito
    # 2 comparte cliente_id=1 (default de _credito), su nombre debe salir
    # del mismo cache -- pero acá probamos que un cliente_id sin match cae
    # a "" en vez de reventar (nunca 500).


def test_proximas_cuotas_join_cliente_ausente_no_revienta(auth_headers):
    credito = _credito(1, "ACTIVO", cuotas=1)
    cuota = CuotaProgramada(
        id=1, credito_id=1, numero_cuota=1, fecha_vencimiento=HOY + timedelta(days=3), monto_esperado=Decimal("350000.00")
    )
    credito_repo = FakeCreditoRepository([credito], cronogramas={1: [cuota]})
    client = _client(credito_repo, FakeClienteRepository([]))  # ningún Cliente registrado
    try:
        respuesta = client.get("/tablero/proximas-cuotas", headers=auth_headers)
    finally:
        app.dependency_overrides.clear()

    assert respuesta.status_code == 200
    cuerpo = respuesta.json()
    assert len(cuerpo) == 1
    assert cuerpo[0]["cliente_nombre"] == ""


def test_proximas_cuotas_respeta_el_parametro_dias(auth_headers):
    credito = _credito(1, "ACTIVO", cuotas=1)
    cuota = CuotaProgramada(
        id=1, credito_id=1, numero_cuota=1, fecha_vencimiento=HOY + timedelta(days=15), monto_esperado=Decimal("350000.00")
    )
    credito_repo = FakeCreditoRepository([credito], cronogramas={1: [cuota]})
    client = _client(credito_repo)
    try:
        respuesta_default = client.get("/tablero/proximas-cuotas", headers=auth_headers)
        respuesta_30 = client.get("/tablero/proximas-cuotas?dias=30", headers=auth_headers)
    finally:
        app.dependency_overrides.clear()

    assert respuesta_default.json() == []
    assert len(respuesta_30.json()) == 1
    assert respuesta_30.json()[0]["dias"] == 15


def test_proximas_cuotas_cuota_ya_atrasada_nunca_aparece_tambien_como_proxima(auth_headers):
    # Boundaries & Constraints: la cuota_actual atrasada de un Credito nunca
    # cuenta también entre las filas próximas, incluso con una ventana grande.
    credito = _credito(1, "ATRASADO", dias_gracia=5, cuotas=1)
    cuota = CuotaProgramada(
        id=1, credito_id=1, numero_cuota=1, fecha_vencimiento=HOY - timedelta(days=10), monto_esperado=Decimal("3500.00")
    )
    credito_repo = FakeCreditoRepository([credito], cronogramas={1: [cuota]})
    client = _client(credito_repo)
    try:
        respuesta = client.get("/tablero/proximas-cuotas?dias=30", headers=auth_headers)
    finally:
        app.dependency_overrides.clear()

    cuerpo = respuesta.json()
    assert len(cuerpo) == 1
    assert cuerpo[0]["atrasada"] is True
