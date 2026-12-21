"""Team and membership models (PRD Section 18 — RBAC / org controls).

`TeamMembership` ties an API key (the caller's credential) to a team with a
role. Project access is gated on membership in the team that owns the project.
"""

from typing import Annotated, Optional
import uuid

from sqlalchemy import String, ForeignKey, Text, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin
from app.models.project import intpk


class Team(Base, TimestampMixin):
    __tablename__ = "teams"

    id: Mapped[intpk]
    public_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), default=uuid.uuid4, unique=True, nullable=False
    )
    organization_id: Mapped[int] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    slug: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    # ------------------------------------------------------------------ rels
    organization: Mapped["Organization"] = relationship(back_populates="teams")
    memberships: Mapped[list["TeamMembership"]] = relationship(
        back_populates="team", cascade="all, delete-orphan"
    )
    projects: Mapped[list["Project"]] = relationship(back_populates="team", cascade="all, delete-orphan")

    __table_args__ = (
        # Unique slug within an organization.
        {},
    )

    def __repr__(self) -> str:  # pragma: no cover
        return f"<Team(id={self.id}, slug={self.slug!r})>"


class TeamMembership(Base, TimestampMixin):
    __tablename__ = "team_memberships"

    id: Mapped[intpk]
    team_id: Mapped[int] = mapped_column(
        ForeignKey("teams.id", ondelete="CASCADE"), nullable=False, index=True
    )
    # The API key of the member (caller credential).
    api_key: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    role: Mapped[str] = mapped_column(String(32), default="member", nullable=False)  # owner | admin | member | viewer

    # ------------------------------------------------------------------ rels
    team: Mapped["Team"] = relationship(back_populates="memberships")

    __table_args__ = (
        # One membership per (team, api_key).
        {},
    )

    def __repr__(self) -> str:  # pragma: no cover
        return f"<TeamMembership(team_id={self.team_id}, api_key={self.api_key[:4]!r}, role={self.role!r})>"
