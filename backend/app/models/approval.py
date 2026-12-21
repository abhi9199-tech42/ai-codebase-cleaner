"""Approval ORM model (developer approval workflow, PRD Section 13)."""

from typing import Optional

from sqlalchemy import ForeignKey, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin
from app.models.project import intpk


class Approval(Base, TimestampMixin):
    __tablename__ = "approvals"

    id: Mapped[intpk]
    patch_id: Mapped[int] = mapped_column(ForeignKey("patches.id", ondelete="CASCADE"), nullable=False, index=True)

    decision: Mapped[str] = mapped_column(String(16), nullable=False)  # approved | rejected
    decided_by: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    comments: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    # ------------------------------------------------------------------ rels
    patch: Mapped["Patch"] = relationship(back_populates="approvals")
