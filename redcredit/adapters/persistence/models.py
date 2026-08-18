from sqlalchemy import String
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
