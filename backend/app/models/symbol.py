"""Symbol ORM model — functions, classes, methods, API endpoints."""

from typing import Annotated, Optional

from sqlalchemy import ForeignKey, Integer, JSON, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.models.project import intpk


class Symbol(Base):
    __tablename__ = "symbols"

    id: Mapped[intpk]
    file_id: Mapped[int] = mapped_column(ForeignKey("files.id", ondelete="CASCADE"), nullable=False, index=True)

    symbol_type: Mapped[str] = mapped_column(
        String(32), nullable=False
    )  # function | class | method | api_endpoint
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    qualified_name: Mapped[Optional[str]] = mapped_column(String(512), nullable=True)

    line_start: Mapped[int] = mapped_column(Integer, nullable=False)
    line_end: Mapped[int] = mapped_column(Integer, nullable=False)

    docstring: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    cyclomatic_complexity: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)

    is_async: Mapped[bool] = mapped_column(default=False, nullable=False)
    is_api_endpoint: Mapped[bool] = mapped_column(default=False, nullable=False)
    http_method: Mapped[Optional[str]] = mapped_column(String(16), nullable=True)
    route_path: Mapped[Optional[str]] = mapped_column(String(512), nullable=True)

    decorators: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    returns_annotation: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)

    # ------------------------------------------------------------------ rels
    file: Mapped["File"] = relationship(back_populates="symbols")

    def __repr__(self) -> str:  # pragma: no cover
        return f"<Symbol(id={self.id}, type={self.symbol_type}, name={self.name!r})>"
