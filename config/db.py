"""SQLAlchemy database configuration for MaintainRec."""

import os

from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from config.settings import settings

# Resolve SQLite path relative to project root so it always writes next to the code.
_db_path = os.path.join(settings.PROJECT_ROOT, settings.DB_PATH)
engine = create_engine(
    f"sqlite:///{_db_path}",
    echo=False,
    connect_args={"check_same_thread": False},
)

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


class Base(DeclarativeBase):
    """Declarative base for all ORM models."""

    pass


def get_db():
    """Dependency / context manager that yields a session and closes it after use."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def init_db() -> None:
    """Create all tables defined in Base.metadata (idempotent)."""
    from models import Base as _models_base  # noqa: F401 – forces metadata registration

    Base.metadata.create_all(bind=engine)
