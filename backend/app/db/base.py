"""SQLAlchemy declarative base with shared columns."""

from datetime import datetime
from typing import Annotated

from sqlalchemy import DateTime, func
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

# Convenience annotated types to keep models concise.
intpk = Annotated[int, mapped_column(primary_key=True)]


class TimestampMixin:
    """Mixin adding created_at / updated_at timestamps (server-managed)."""

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )


class Base(DeclarativeBase):
    """Base class for all ORM models."""

    pass
