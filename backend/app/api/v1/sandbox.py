"""Sandbox endpoints — gVisor isolation status + sandboxed command execution."""

from typing import Any, Optional
from uuid import UUID

from fastapi import APIRouter, Body, Depends, HTTPException
from sqlalchemy.orm import Session

from app.api.deps import ApiKey, get_db
from app.models.project import Project
from app.services.sandbox_service import (
    create_workspace_copy,
    get_sandbox_status,
    run_in_sandbox,
)

router = APIRouter()


@router.get("/status")
def sandbox_status(api_key: ApiKey = None):
    return get_sandbox_status().as_dict()


@router.post("/run")
def run_sandbox(
    payload: Any = Body(...),
    db: Session = Depends(get_db),
    api_key: ApiKey = None,
):
    """Run a command inside the sandbox.

    Accepts either a raw command list (legacy) or an object
    ``{command: [...], project_id?: uuid, timeout_s?: int,
    require_isolated?: bool, workdir?: "workspace" | "temp"}``.

    require_isolated defaults to True: commands run inside gVisor and fail
    closed when gVisor is unavailable. Set require_isolated=False only for
    non-modifying dev commands.
    """
    project: Optional[Project] = None
    extra: dict[str, Any] = {}
    if isinstance(payload, list):
        command = payload
    elif isinstance(payload, dict):
        command = payload.get("command")
        extra = payload
    else:
        raise HTTPException(status_code=400, detail="Body must be a command list or object")

    if not isinstance(command, list) or not command or not all(isinstance(c, str) for c in command):
        raise HTTPException(status_code=400, detail="command must be a non-empty list of strings")

    timeout_s = extra.get("timeout_s")
    require_isolated = bool(extra.get("require_isolated", True))
    workspace: Optional[str] = None
    project_id = extra.get("project_id")
    if project_id:
        try:
            project_uuid = UUID(str(project_id))
        except ValueError as exc:
            raise HTTPException(status_code=400, detail="Invalid project_id") from exc
        project = (
            db.query(Project)
            .filter(Project.public_id == project_uuid, Project.owner_api_key == api_key)
            .first()
        )
        if project is None:
            raise HTTPException(status_code=404, detail="Project not found")
        if project.local_path:
            workspace = create_workspace_copy(project.local_path)

    try:
        rewritten = list(command)
        if project and project.local_path:
            host_root = project.local_path.rstrip("/")
            rewritten = [
                "/workspace" + arg[len(host_root):] if arg == host_root or arg.startswith(host_root + "/")
                else ("/workspace" if arg == host_root else arg)
                for arg in command
            ]
            if "/workspace" in rewritten:
                pass
            elif not any(arg.startswith("/workspace") for arg in rewritten):
                # Commands like ``ls -la`` run against the project workspace copy.
                rewritten = ["/bin/sh", "-c", 'cd /workspace && exec "$@"', "sh", *rewritten]
        result = run_in_sandbox(
            rewritten,
            workdir=workspace,
            timeout_s=int(timeout_s) if timeout_s else None,
            require_isolated=require_isolated,
        )
    finally:
        if workspace:
            import shutil

            shutil.rmtree(workspace, ignore_errors=True)

    return {
        "success": result.success,
        "returncode": result.returncode,
        "stdout": result.stdout,
        "stderr": result.stderr,
        "duration_ms": result.duration_ms,
        "isolated": result.isolated,
        "runtime": result.runtime,
        "platform": result.platform,
        "network": result.network,
        "timed_out": result.timed_out,
        "warning": result.warning,
    }


@router.post("/prepare/{project_id}")
def prepare_sandbox_dependencies(
    project_id: UUID,
    api_key: ApiKey,
    db: Session = Depends(get_db),
):
    """Pre-install project dependencies into <project.local_path>/.venv for offline gVisor runs."""
    import subprocess
    import sys
    from pathlib import Path

    project = (
        db.query(Project)
        .filter(Project.public_id == project_id, Project.owner_api_key == api_key)
        .first()
    )
    if project is None or not project.local_path:
        raise HTTPException(status_code=404, detail="Project not found")

    root = Path(project.local_path).resolve()
    venv_dir = root / ".venv"
    pip_bin = venv_dir / "bin" / "pip"
    if not pip_bin.exists():
        subprocess.run([sys.executable, "-m", "venv", str(venv_dir)], check=True)

    installed = []
    req_file = root / "requirements.txt"
    if req_file.is_file():
        subprocess.run([str(pip_bin), "install", "-r", str(req_file)], cwd=str(root), check=True)
        installed.append("requirements.txt")

    if (root / "pyproject.toml").is_file() or (root / "setup.py").is_file():
        subprocess.run([str(pip_bin), "install", "-e", "."], cwd=str(root), check=True)
        installed.append("editable-package")

    return {"prepared": True, "venv": str(venv_dir), "installed": installed}
