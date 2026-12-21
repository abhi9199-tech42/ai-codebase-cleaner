"""Execution sandbox — real gVisor (`runsc`) isolation boundary (PRD Section 10).

Phase 3 code modification is gated on an isolated execution boundary. This
module runs untrusted repository commands/tests inside a **gVisor** sandbox
(``runsc do``, rootless, ptrace platform, no network) with:

* a restricted root filesystem (only allow-listed system dirs + disposable
  workspace mount; the host project is never mounted at its real path),
* a writable tmpfs overlay so sandbox writes never reach the host,
* no network (``--network=none``; loopback only),
* CPU/wall-clock timeouts and a virtual-memory ulimit,
* a disposable workspace mount (writes are not persisted to the host),
* execution logs (captured stdout/stderr/duration/runtime metadata).

If ``runsc`` is unavailable, a non-isolated local subprocess fallback is used
only for non-modifying dev commands. Validation and patch application call
with ``require_isolated=True`` and fail closed instead of silently running
untrusted code outside an isolation boundary.
"""

from __future__ import annotations

import os
import shutil
import signal
import subprocess
import tempfile
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

from app.core.config import settings

_BACKEND_ROOT = Path(__file__).resolve().parents[2]
_MAX_OUTPUT_CHARS = 200_000

# Host system directories mounted read-only inside the gVisor root filesystem.
_SYSTEM_DIRS = ("/usr", "/lib", "/lib64", "/bin", "/sbin", "/etc")


@dataclass
class SandboxResult:
    success: bool
    returncode: Optional[int]
    stdout: str
    stderr: str
    duration_ms: int
    isolated: bool
    runtime: str = "local"
    platform: Optional[str] = None
    network: str = "host"
    timed_out: bool = False
    warning: Optional[str] = None
    command: list[str] = field(default_factory=list)


@dataclass
class SandboxStatus:
    runtime: str  # gvisor | local
    available: bool
    isolated: bool
    version: Optional[str] = None
    platform: Optional[str] = None
    network: str = "none"
    rootless: bool = True
    binary: Optional[str] = None
    reason: Optional[str] = None
    features: dict[str, object] = field(default_factory=dict)

    def as_dict(self) -> dict[str, object]:
        return {
            "runtime": self.runtime,
            "available": self.available,
            "isolated": self.isolated,
            "version": self.version,
            "platform": self.platform,
            "network": self.network,
            "rootless": self.rootless,
            "binary": self.binary,
            "reason": self.reason,
            "features": self.features,
            "isolation_boundary": (
                "gVisor (runsc) user-space kernel sandbox"
                if self.isolated
                else "none — unisolated local subprocess fallback"
            ),
        }


def _find_runsc() -> Optional[str]:
    candidates: list[str] = []
    if settings.SANDBOX_RUNSC_PATH:
        candidates.append(settings.SANDBOX_RUNSC_PATH)
    candidates.extend(
        [
            str(_BACKEND_ROOT / "bin" / "runsc"),
            str(_BACKEND_ROOT / ".sandbox" / "runsc"),
        ]
    )
    which = shutil.which("runsc")
    if which:
        candidates.append(which)
    for candidate in candidates:
        if candidate and os.path.isfile(candidate) and os.access(candidate, os.X_OK):
            return os.path.abspath(candidate)
    return None


def _find_venv() -> Optional[str]:
    if settings.SANDBOX_PYTHON_VENV and os.path.isfile(
        os.path.join(settings.SANDBOX_PYTHON_VENV, "bin", "python")
    ):
        return os.path.abspath(settings.SANDBOX_PYTHON_VENV)
    candidate = _BACKEND_ROOT / ".venv"
    if (candidate / "bin" / "python").exists():
        return str(candidate)
    return None


def _runsc_version(binary: str) -> Optional[str]:
    try:
        proc = subprocess.run(
            [binary, "--version"],
            capture_output=True,
            text=True,
            timeout=5,
            env={
                "PATH": "/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin",
                "HOME": tempfile.gettempdir(),
            },
        )
        if proc.returncode == 0:
            line = (proc.stdout or proc.stderr or "").strip().splitlines()[0]
            return line.strip() or None
    except Exception:
        return None
    return None


def get_sandbox_status() -> SandboxStatus:
    """Report whether a real isolated runtime is available."""
    mode = (settings.SANDBOX_RUNTIME or "auto").lower()
    if mode == "local":
        return SandboxStatus(
            runtime="local",
            available=True,
            isolated=False,
            platform="host",
            network="host",
            rootless=False,
            reason="SANDBOX_RUNTIME=local forces the unisolated local fallback.",
        )

    binary = _find_runsc()
    if binary is not None:
        version = _runsc_version(binary)
        if version:
            return SandboxStatus(
                runtime="gvisor",
                available=True,
                isolated=True,
                version=version,
                platform=settings.SANDBOX_PLATFORM,
                network="none",
                rootless=True,
                binary=binary,
                reason=None,
                features={
                    "disposable_overlay": True,
                    "restricted_rootfs": True,
                    "network_disabled": True,
                    "memory_limit_mb": settings.SANDBOX_MEMORY_MB,
                    "cpu_limit_seconds": settings.SANDBOX_CPU_SECONDS,
                    "wall_timeout_seconds": settings.SANDBOX_TIMEOUT_SECONDS,
                    "allowlisted_mounts": True,
                    "execution_logs": True,
                },
            )

    reason = (
        "gVisor runtime requested but no working `runsc` binary was found."
        if mode == "gvisor"
        else "gVisor `runsc` binary not found; using unisolated local fallback for dev commands."
    )
    return SandboxStatus(
        runtime="local" if mode == "auto" else "gvisor",
        available=mode == "auto",
        isolated=False,
        platform="host",
        network="host",
        rootless=False,
        binary=None,
        reason=reason,
    )


def _rewrite_workspace_args(command: list[str], workdir: str) -> list[str]:
    """Map host workdir paths in argv to the sandbox mount point."""
    wd = os.path.abspath(workdir).rstrip(os.sep)
    out: list[str] = []
    for arg in command:
        if arg == wd:
            out.append("/workspace")
        elif arg.startswith(wd + os.sep):
            out.append("/workspace" + arg[len(wd):])
        else:
            out.append(arg)
    return out


def _truncate(text: str) -> str:
    if len(text) > _MAX_OUTPUT_CHARS:
        return text[:_MAX_OUTPUT_CHARS] + "\n...[output truncated]..."
    return text


def _run_gvisor(
    binary: str,
    command: list[str],
    workdir: Optional[str],
    timeout_s: int,
    extra_mounts: Optional[list[tuple[str, str]]] = None,
) -> SandboxResult:
    start = time.time()
    state_dir = tempfile.mkdtemp(prefix="runsc-state-")
    rootfs_dir = tempfile.mkdtemp(prefix="runsc-rootfs-")
    ephemeral_workdir: Optional[str] = None
    try:
        if workdir:
            if not os.path.isdir(workdir):
                return SandboxResult(
                    success=False,
                    returncode=-2,
                    stdout="",
                    stderr=f"Sandbox workdir does not exist: {workdir}",
                    duration_ms=int((time.time() - start) * 1000),
                    isolated=False,
                    runtime="gvisor",
                    platform=settings.SANDBOX_PLATFORM,
                    network="none",
                    command=list(command),
                )
            mount_workdir = os.path.abspath(workdir)
            run_args = _rewrite_workspace_args(command, mount_workdir)
        else:
            ephemeral_workdir = tempfile.mkdtemp(prefix="runsc-work-")
            mount_workdir = ephemeral_workdir
            run_args = list(command)

        args: list[str] = [
            binary,
            f"--root={state_dir}",
            "--rootless",
            "--network=none",
            f"--platform={settings.SANDBOX_PLATFORM}",
            "--ignore-cgroups",
            "do",
            "--quiet",
            f"--root={rootfs_dir}",
        ]

        for sys_dir in _SYSTEM_DIRS:
            if os.path.exists(sys_dir):
                args.extend(["--volume", f"{sys_dir}:{sys_dir}"])

        args.extend(["--volume", f"{mount_workdir}:/workspace"])

        venv = _find_venv()
        if venv:
            args.extend(["--volume", f"{venv}:/venv"])

        for src, dst in extra_mounts or []:
            if os.path.exists(src):
                args.extend(["--volume", f"{os.path.abspath(src)}:{dst}"])

        memory_kb = max(256, int(settings.SANDBOX_MEMORY_MB)) * 1024
        cpu_s = max(1, int(settings.SANDBOX_CPU_SECONDS))
        script = (
            f"ulimit -v {memory_kb} 2>/dev/null || true; "
            f"ulimit -t {cpu_s} 2>/dev/null || true; "
            "cd /workspace && "
            "export PATH=/venv/bin:/usr/local/bin:/usr/bin:/bin "
            "HOME=/tmp TMPDIR=/tmp PYTHONPATH=/workspace "
            "PYTHONDONTWRITEBYTECODE=1 LANG=C.UTF-8; "
            'exec "$@"'
        )
        args.extend(["--", "/bin/sh", "-c", script, "sh", *run_args])

        proc = subprocess.Popen(
            args,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            start_new_session=True,
            env={
                "PATH": "/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin",
                "HOME": tempfile.gettempdir(),
                "LANG": "C.UTF-8",
            },
        )
        timed_out = False
        try:
            stdout, stderr = proc.communicate(timeout=timeout_s)
        except subprocess.TimeoutExpired:
            timed_out = True
            try:
                os.killpg(proc.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            stdout, stderr = proc.communicate()

        stdout = _truncate(stdout or "")
        stderr = _truncate(stderr or "")
        returncode = -1 if timed_out else proc.returncode
        if timed_out:
            stderr = (stderr + f"\nCommand timed out after {timeout_s}s").strip()

        # A setup failure (e.g. sandbox could not be created) is not isolated
        # execution of the requested command; surface it as such to callers.
        setup_failed = (
            not timed_out
            and proc.returncode != 0
            and ("creating container:" in stderr or "cannot create sandbox" in stderr)
            and not stdout
        )
        return SandboxResult(
            success=(proc.returncode == 0 and not timed_out and not setup_failed),
            returncode=returncode,
            stdout=stdout,
            stderr=stderr,
            duration_ms=int((time.time() - start) * 1000),
            isolated=not setup_failed,
            runtime="gvisor",
            platform=settings.SANDBOX_PLATFORM,
            network="none",
            timed_out=timed_out,
            warning=None if not setup_failed else "gVisor sandbox setup failed; command was not run.",
            command=list(command),
        )
    except FileNotFoundError:
        return SandboxResult(
            success=False,
            returncode=-2,
            stdout="",
            stderr="gVisor runsc binary not found while starting sandbox.",
            duration_ms=int((time.time() - start) * 1000),
            isolated=False,
            runtime="gvisor",
            platform=settings.SANDBOX_PLATFORM,
            network="none",
            command=list(command),
        )
    except Exception as exc:  # pragma: no cover - defensive
        return SandboxResult(
            success=False,
            returncode=-2,
            stdout="",
            stderr=f"Sandbox error: {exc}",
            duration_ms=int((time.time() - start) * 1000),
            isolated=False,
            runtime="gvisor",
            platform=settings.SANDBOX_PLATFORM,
            network="none",
            command=list(command),
        )
    finally:
        shutil.rmtree(state_dir, ignore_errors=True)
        shutil.rmtree(rootfs_dir, ignore_errors=True)
        if ephemeral_workdir:
            shutil.rmtree(ephemeral_workdir, ignore_errors=True)


def _run_local_fallback(
    command: list[str], workdir: Optional[str], timeout_s: int
) -> SandboxResult:
    """Unisolated local subprocess fallback for non-modifying dev commands."""
    start = time.time()
    ephemeral = None
    if workdir is None:
        ephemeral = tempfile.mkdtemp(prefix="local-sandbox-")
        workdir = ephemeral
    try:
        proc = subprocess.run(
            command,
            cwd=workdir,
            capture_output=True,
            text=True,
            timeout=timeout_s,
            env={
                "PATH": "/usr/local/bin:/usr/bin:/bin",
                "HOME": tempfile.gettempdir(),
                "PYTHONDONTWRITEBYTECODE": "1",
            },
        )
        return SandboxResult(
            success=proc.returncode == 0,
            returncode=proc.returncode,
            stdout=_truncate(proc.stdout or ""),
            stderr=_truncate(proc.stderr or ""),
            duration_ms=int((time.time() - start) * 1000),
            isolated=False,
            runtime="local",
            platform="host",
            network="host",
            warning=(
                "Local-dev fallback only; not a gVisor/microVM boundary. "
                "Code modification and validation require an isolated runtime."
            ),
            command=list(command),
        )
    except subprocess.TimeoutExpired as exc:
        out = exc.stdout.decode(errors="replace") if isinstance(exc.stdout, bytes) else (exc.stdout or "")
        err = exc.stderr.decode(errors="replace") if isinstance(exc.stderr, bytes) else (exc.stderr or "")
        return SandboxResult(
            success=False,
            returncode=-1,
            stdout=_truncate(out),
            stderr=_truncate((err + f"\nCommand timed out after {timeout_s}s").strip()),
            duration_ms=int((time.time() - start) * 1000),
            isolated=False,
            runtime="local",
            platform="host",
            network="host",
            timed_out=True,
            command=list(command),
        )
    except Exception as exc:
        return SandboxResult(
            success=False,
            returncode=-2,
            stdout="",
            stderr=str(exc),
            duration_ms=0,
            isolated=False,
            runtime="local",
            platform="host",
            network="host",
            warning="Local-dev fallback only; not a gVisor/microVM boundary.",
            command=list(command),
        )
    finally:
        if ephemeral:
            shutil.rmtree(ephemeral, ignore_errors=True)


def run_in_sandbox(
    command: list[str],
    workdir: Optional[str] = None,
    timeout_s: Optional[int] = None,
    require_isolated: bool = False,
    extra_mounts: Optional[list[tuple[str, str]]] = None,
) -> SandboxResult:
    """Run a command inside the sandbox.

    ``require_isolated=True`` fails closed when gVisor is unavailable; this is
    mandatory for patch application, test execution and validation.
    """
    timeout = int(timeout_s or settings.SANDBOX_TIMEOUT_SECONDS)
    if not command or not all(isinstance(part, str) for part in command):
        return SandboxResult(
            success=False,
            returncode=-2,
            stdout="",
            stderr="Command must be a non-empty list of strings.",
            duration_ms=0,
            isolated=False,
            runtime="local",
            timed_out=False,
            warning="Invalid sandbox command.",
            command=[],
        )

    status = get_sandbox_status()
    if status.runtime == "gvisor" and status.isolated and status.binary:
        return _run_gvisor(
            status.binary,
            command,
            workdir,
            timeout,
            extra_mounts=extra_mounts,
        )

    if require_isolated:
        return SandboxResult(
            success=False,
            returncode=-3,
            stdout="",
            stderr=(
                "Isolated sandbox unavailable: "
                + (status.reason or "gVisor runtime not found.")
                + " Refusing to execute outside an isolation boundary."
            ),
            duration_ms=0,
            isolated=False,
            runtime=status.runtime,
            platform=status.platform,
            network=status.network,
            warning=status.reason,
            command=list(command),
        )

    return _run_local_fallback(command, workdir, timeout)


def create_workspace_copy(source_dir: str) -> str:
    """Create a disposable copy of a project for sandboxed modification."""
    if not source_dir or not os.path.isdir(source_dir):
        raise ValueError(f"Project source directory not found: {source_dir}")
    target = tempfile.mkdtemp(prefix="ai-cleaner-workspace-")
    shutil.copytree(
        source_dir,
        target,
        dirs_exist_ok=True,
        ignore=shutil.ignore_patterns(
            "__pycache__", ".pytest_cache", "*.pyc", ".git", ".venv", "node_modules"
        ),
    )
    return target
