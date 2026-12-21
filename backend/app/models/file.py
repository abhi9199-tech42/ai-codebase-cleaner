"""File ORM model."""

from typing import Annotated, Optional
import uuid

from sqlalchemy import Boolean, ForeignKey, Integer, JSON, String, Text, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.models.project import intpk


class File(Base):
    __tablename__ = "files"

    id: Mapped[intpk]
    public_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), default=uuid.uuid4, unique=True, nullable=False
    )

    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True)

    # Repository-relative path (e.g. src/api/routes.py).
    path: Mapped[str] = mapped_column(String(1024), nullable=False)
    language: Mapped[str] = mapped_column(String(64), default="python", nullable=False)

    size_bytes: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    sha256: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)

    is_python: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    is_entry_point: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    # Parsing result.
    parsed: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    parse_error: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    # Framework hints detected within this file (e.g. fastapi route file).
    framework_hints: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)

    # ------------------------------------------------------------------ rels
    project: Mapped["Project"] = relationship(back_populates="files")
    symbols: Mapped[list["Symbol"]] = relationship(back_populates="file", cascade="all, delete-orphan")
    findings: Mapped[list["Finding"]] = relationship(back_populates="file", cascade="all, delete-orphan")

    def __repr__(self) -> str:  # pragma: no cover
        return f"<File(id={self.id}, path={self.path!r})>"
