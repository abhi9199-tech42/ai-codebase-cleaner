"""FastAPI dependencies."""

from typing import Annotated
from uuid import UUID

from fastapi import Depends, Header, HTTPException, status
from sqlalchemy.orm import Session

from app.core.config import settings
from app.db.session import SessionLocal

DbSession = Annotated[Session, Depends]


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def get_api_key(
    authorization: Annotated[str | None, Header()] = None,
    x_api_key: Annotated[str | None, Header()] = None,
) -> str:
    """Require a valid API key on state-changing / data routes.

    Accepts the key as `Authorization: Bearer <key>` or `X-API-Key: <key>`.
    System routes (GET /api/v1, GET /api/v1/health, /health, /, /docs) do not
    use this dependency and stay public.
    """
    provided = None
    if authorization and authorization.lower().startswith("bearer "):
        provided = authorization[len("bearer "):].strip()
    elif x_api_key:
        provided = x_api_key.strip()

    if not provided or provided != settings.API_KEY:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or missing API key",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return provided


ApiKey = Annotated[str, Depends(get_api_key)]


def get_current_project(project_id: UUID):
    """Dependency factory: fetch a project by public_id and check the caller owns it.

    Returns the Project ORM instance. Raises 404 if not found, 403 if not owned.
    Projects with a NULL owner_api_key are treated as unowned and accessible to
    any authenticated caller (backward-compat for projects imported before auth).
    """

    def dependency(
        db: Session = Depends(get_db),
        api_key: str = Depends(get_api_key),
    ):
        from app.models.project import Project

        project = db.query(Project).filter(Project.public_id == project_id).first()
        if project is None:
            raise HTTPException(status_code=404, detail="Project not found")
        if project.owner_api_key is not None and project.owner_api_key != api_key:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Not authorized to access this project",
            )
        return project

    return Depends(dependency)


def check_project_ownership(
    db: Session, project_id: UUID, api_key: str
):
    """Fetch a project by public_id and verify the caller owns it.

    Returns the Project ORM instance. Raises 404 if not found, 403 if not owned.
    Projects with a NULL owner_api_key are treated as unowned and accessible to
    any authenticated caller (backward-compat for projects imported before auth).
    """
    from app.models.project import Project

    project = db.query(Project).filter(Project.public_id == project_id).first()
    if project is None:
        raise HTTPException(status_code=404, detail="Project not found")
    # Project owner always has access.
    if project.owner_api_key is not None and project.owner_api_key == api_key:
        return project
    # Team-restricted project: caller must be a member of the project's team.
    if project.team_id is not None:
        check_team_access(db, project.team_id, api_key)
        return project
    # No owner and no team -> any authenticated caller (backward compat).
    return project


def check_team_access(
    db: Session, team_id: int, api_key: str
):
    """Verify the caller (API key) is a member of the given team.

    Returns the TeamMembership if authorized. Raises 404 if the team does not
    exist, 403 if the caller is not a member. The team's organization owner
    (owner_api_key) is always authorized.
    """
    from app.models.organization import Organization
    from app.models.team import Team, TeamMembership

    team = db.query(Team).filter(Team.id == team_id).first()
    if team is None:
        raise HTTPException(status_code=404, detail="Team not found")

    # Organization owner always has access to any team in their org.
    org = db.query(Organization).filter(Organization.id == team.organization_id).first()
    if org is not None and org.owner_api_key is not None and org.owner_api_key == api_key:
        return True

    membership = (
        db.query(TeamMembership)
        .filter(TeamMembership.team_id == team_id, TeamMembership.api_key == api_key)
        .first()
    )
    if membership is None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Not a member of this team",
        )
    return membership


def require_team_membership(team_id: int):
    """Dependency factory: enforce team membership for team-scoped routes."""

    def dependency(db: Session = Depends(get_db), api_key: str = Depends(get_api_key)):
        return check_team_access(db, team_id, api_key)

    return Depends(dependency)


def check_project_team_access(
    db: Session, project_id: UUID, api_key: str
):
    """Fetch a project and enforce project ownership OR team membership.

    Returns the Project. Raises 404 if not found, 403 if neither the project
    owner nor a member of the project's team. Projects with no team and a NULL
    owner_api_key remain accessible to any authenticated caller.
    """
    from app.models.project import Project

    project = db.query(Project).filter(Project.public_id == project_id).first()
    if project is None:
        raise HTTPException(status_code=404, detail="Project not found")

    # Project owner always has access.
    if project.owner_api_key is not None and project.owner_api_key == api_key:
        return project

    # No team restriction -> any authenticated caller (backward compat).
    if project.team_id is None:
        return project

    # Team-restricted: caller must be a member of the project's team.
    check_team_access(db, project.team_id, api_key)
    return project
