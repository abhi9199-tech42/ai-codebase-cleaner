"""Database engine and session factory.

Supports SQLite (default dev) and PostgreSQL (production via DATABASE_URL).
"""

from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import NullPool

from app.core.config import settings
from app.db.base import Base

# Import all ORM models so they are registered on Base.metadata before
# create_all() is called (see init_db).
import app.models  # noqa: F401

# SQLite + uvicorn: use NullPool to avoid connection pooling issues where
# connections can become read-only across threads/requests.
engine = create_engine(
    settings.DATABASE_URL,
    poolclass=NullPool,
    connect_args={"check_same_thread": False} if settings.DATABASE_URL.startswith("sqlite") else {},
)

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


def get_db() -> Session:
    """FastAPI dependency that yields a request-scoped SQLAlchemy session."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def init_db() -> None:
    """Create all tables. Intended for local dev; production uses Alembic."""
    Base.metadata.create_all(bind=engine)
