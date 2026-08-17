from collections.abc import Generator

from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker


class _DBSettings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="", extra="ignore")

    database_url: str = "postgresql+psycopg://localhost/redcredit"


settings = _DBSettings()

# pool_pre_ping recicla conexiones cerradas por el autosuspend de Neon.
# prepare_threshold=None desactiva statements preparados a nivel de sesión:
# el pooler de Neon corre PgBouncer en modo `transaction`, que no los soporta
# (ver Consistency Conventions en ARCHITECTURE-SPINE.md).
engine = create_engine(
    settings.database_url,
    pool_pre_ping=True,
    connect_args={"prepare_threshold": None},
)

SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)


class Base(DeclarativeBase):
    pass


def get_db() -> Generator[Session, None, None]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
