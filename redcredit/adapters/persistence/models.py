from datetime import datetime
from decimal import Decimal

from sqlalchemy import Boolean, DateTime, ForeignKey, Numeric, String, func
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
