from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import Boolean, Date, DateTime, ForeignKey, Numeric, String, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column

from redcredit.adapters.persistence.db import Base


class UsuarioModel(Base):
    __tablename__ = "usuarios"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    nombre: Mapped[str] = mapped_column(String(120), nullable=False)
    login: Mapped[str] = mapped_column(String(80), nullable=False, unique=True, index=True)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)


class ClienteModel(Base):
    __tablename__ = "clientes"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    # Server-generado tras el insert (CLI-{id:05d}) -- ver SqlAlchemyClienteRepository.create.
    codigo: Mapped[str] = mapped_column(String(20), nullable=False)
    nombre_apellidos: Mapped[str] = mapped_column(String(160), nullable=False)
    cedula: Mapped[str] = mapped_column(String(20), nullable=False, unique=True, index=True)
    direccion: Mapped[str] = mapped_column(String(255), nullable=False)
    telefono: Mapped[str] = mapped_column(String(30), nullable=False)


class ConfiguracionComisionModel(Base):
    __tablename__ = "configuracion_comision"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    pct_seguro: Mapped[Decimal] = mapped_column(Numeric(5, 2), nullable=False)
    pct_gestion_cupo: Mapped[Decimal] = mapped_column(Numeric(5, 2), nullable=False)
    pct_gestion_admin: Mapped[Decimal] = mapped_column(Numeric(5, 2), nullable=False)
    # Server-generado en el insert -- ver SqlAlchemyConfiguracionComisionRepository.create.
    # get_vigente() ordena por esta columna DESC (con id DESC como desempate) para
    # devolver siempre la versión más reciente (AD-3, append-only).
    vigente_desde: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    activo: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    creado_por_usuario_id: Mapped[int] = mapped_column(ForeignKey("usuarios.id"), nullable=False)


class CreditoModel(Base):
    __tablename__ = "creditos"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    cliente_id: Mapped[int] = mapped_column(ForeignKey("clientes.id"), nullable=False)
    fecha_credito: Mapped[date] = mapped_column(Date, nullable=False)
    modalidad: Mapped[str] = mapped_column(String(20), nullable=False)
    monto_prestado: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    tasa_interes: Mapped[Decimal] = mapped_column(Numeric(5, 2), nullable=False)
    tasa_cobros_admin: Mapped[Decimal] = mapped_column(Numeric(5, 2), nullable=False)
    cuotas: Mapped[int] = mapped_column(nullable=False)
    valor_cuota: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    pct_mora: Mapped[Decimal] = mapped_column(Numeric(5, 2), nullable=False)
    dias_gracia: Mapped[int] = mapped_column(nullable=False)
    estado: Mapped[str] = mapped_column(String(20), nullable=False)
    # Self-FK -- solo se llena en un refinanciamiento (Story 7), nunca en esta historia.
    credito_anterior_id: Mapped[int | None] = mapped_column(ForeignKey("creditos.id"), nullable=True)
    # Snapshot de ConfiguracionComision vigente al crearse (FR-8) -- ver Credito
    # (domain/entities/credito.py) para por qué nunca es una FK.
    pct_seguro_aplicado: Mapped[Decimal] = mapped_column(Numeric(5, 2), nullable=False)
    pct_gestion_cupo_aplicado: Mapped[Decimal] = mapped_column(Numeric(5, 2), nullable=False)
    pct_gestion_admin_aplicado: Mapped[Decimal] = mapped_column(Numeric(5, 2), nullable=False)
    creado_por_usuario_id: Mapped[int] = mapped_column(ForeignKey("usuarios.id"), nullable=False)
    # Trazabilidad (SM-2) -- mismo patrón que ConfiguracionComisionModel.vigente_desde.
    creado_en: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
    # Auditoría del cambio manual a REFINANCIADO/INACTIVO (Historia 7, FR-16/FR-23) --
    # nullable: None mientras el estado sigue siendo uno de los 3 automáticos, y el
    # motor automático nunca los escribe (ver domain/entities/credito.py).
    estado_modificado_por_usuario_id: Mapped[int | None] = mapped_column(
        ForeignKey("usuarios.id"), nullable=True
    )
    estado_modificado_en: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class CuotaProgramadaModel(Base):
    __tablename__ = "cuotas_programadas"
    __table_args__ = (UniqueConstraint("credito_id", "numero_cuota", name="uq_cuota_programada_credito_numero"),)

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    credito_id: Mapped[int] = mapped_column(ForeignKey("creditos.id"), nullable=False)
    numero_cuota: Mapped[int] = mapped_column(nullable=False)
    fecha_vencimiento: Mapped[date] = mapped_column(Date, nullable=False)
    monto_esperado: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)


class PagoModel(Base):
    __tablename__ = "pagos"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    credito_id: Mapped[int] = mapped_column(ForeignKey("creditos.id"), nullable=False)
    cuota_programada_id: Mapped[int] = mapped_column(ForeignKey("cuotas_programadas.id"), nullable=False)
    fecha_abono: Mapped[date] = mapped_column(Date, nullable=False)
    monto_total: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    monto_mora_aplicado: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    monto_cuota_aplicado: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    monto_capital_aplicado: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    # Usuario autenticado que registró el pago (FR-23) -- nunca del body.
    usuario_id: Mapped[int] = mapped_column(ForeignKey("usuarios.id"), nullable=False)


class ComprobanteModel(Base):
    __tablename__ = "comprobantes"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    pago_id: Mapped[int] = mapped_column(ForeignKey("pagos.id"), nullable=False)
    # Ruta relativa que el cliente ya escribió en su propio disco (AD-8) --
    # el backend nunca recibe ni toca los bytes de la imagen.
    ruta_archivo: Mapped[str] = mapped_column(String(255), nullable=False)
    fecha_subida: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())


class ExtractoGeneradoModel(Base):
    __tablename__ = "extractos_generados"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    credito_id: Mapped[int] = mapped_column(ForeignKey("creditos.id"), nullable=False)
    formato: Mapped[str] = mapped_column(String(20), nullable=False)
    # Trazabilidad (SM-2) -- mismo patrón que CreditoModel.creado_en.
    fecha_generacion: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    # Valores congelados al momento de generarse (AD-4) -- nunca re-derivados
    # en una lectura posterior del Historial.
    snapshot_saldo: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    snapshot_cuotas_pagadas: Mapped[int] = mapped_column(nullable=False)
    snapshot_cuotas_pendientes: Mapped[int] = mapped_column(nullable=False)
    # None cuando el Credito ya está TERMINADO al momento de generarse
    # (Boundaries & Constraints) -- nunca se recalcula después.
    snapshot_proximo_vencimiento: Mapped[date | None] = mapped_column(Date, nullable=True)
