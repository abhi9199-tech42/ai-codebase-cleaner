"""Organization model (PRD Section 18 — Organization-level controls)."""

from typing import Annotated, Optional
import uuid

from sqlalchemy import String, Text, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin
from app.models.project import intpk


class Organization(Base, TimestampMixin):
    __tablename__ = "organizations"

    id: Mapped[intpk]
    public_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), default=uuid.uuid4, unique=True, nullable=False
    )
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    slug: Mapped[str] = mapped_column(String(128), unique=True, nullable=False, index=True)
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    owner_api_key: Mapped[Optional[str]] = mapped_column(String(255), nullable=True, index=True)

    # ------------------------------------------------------------------ rels
    teams: Mapped[list["Team"]] = relationship(back_populates="organization", cascade="all, delete-orphan")
    projects: Mapped[list["Project"]] = relationship(back_populates="organization", cascade="all, delete-orphan")

    def __repr__(self) -> str:  # pragma: no cover
        return f"<Organization(id={self.id}, slug={self.slug!r})>"
