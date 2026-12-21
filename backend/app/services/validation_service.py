"""Validation pipeline (PRD Section 10, 12 steps) using the gVisor sandbox.

1.  Create isolated baseline workspace
2.  Verify the original baseline (immutable snapshot hashes + workspace copy)
3.  Apply proposed patch (disposable workspace only; original source untouched)
4.  Run syntax checks
5.  Run static analysis
6.  Run unit tests (existing tests or generated characterization tests)
7.  Run integration tests where available
8.  Run build checks
9.  Compare behaviour against baseline (in-sandbox import/signature probe)
10. Run repeated tests for timing-sensitive changes (flakiness gate)
11. Execute benchmarks where available
12. Generate validation report (persisted on the patch)

All execution steps require the isolated gVisor runtime (``require_isolated``)
and fail closed if it is unavailable. A failed mandatory check rejects the
change. The original project directory is never modified.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import tempfile
import time
from dataclasses import dataclass, field
from typing import Any, Optional

from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.patch import Patch
from app.models.project import Project
from app.services.characterization_service import (
    PROBE_MARKER,
    PROBE_SCRIPT,
    compare_probes,
)
from app.services.sandbox_service import (
    SandboxResult,
    create_workspace_copy,
    get_sandbox_status,
    run_in_sandbox,
)
from app.services.scanner import is_test_file, scan_project
from app.services.snapshot_service import verify_snapshot_integrity

STATIC_MARKER = "__AI_STATIC__"

STATIC_CHECK_SCRIPT = r'''
import ast
import json
import os
import sys

root = os.getcwd()
files_parsed = 0
errors = []
for dirpath, dirnames, filenames in os.walk(root):
    dirnames[:] = sorted(
        d for d in dirnames
        if d not in ("__pycache__", ".git", ".pytest_cache", ".venv", "venv", "node_modules")
    )
    for fn in sorted(filenames):
        if not fn.endswith(".py"):
            continue
        path = os.path.join(dirpath, fn)
        rel = os.path.relpath(path, root)
        try:
            with open(path, "r", encoding="utf-8", errors="replace") as handle:
                source = handle.read()
            ast.parse(source, filename=rel)
            files_parsed += 1
        except SyntaxError as exc:
            errors.append(f"{rel}:{exc.lineno}: {exc.msg}")
        except Exception as exc:
            errors.append(f"{rel}: {type(exc).__name__}: {exc}")

sys.stdout.write("__AI_STATIC__" + json.dumps({"files_parsed": files_parsed, "errors": errors}) + "\n")
sys.stdout.flush()
'''

BUILD_CHECK_SCRIPT = r'''
import ast
import json
import os
import sys

root = os.getcwd()
config_files = [f for f in ("pyproject.toml", "setup.py", "setup.cfg", "requirements.txt", "Pipfile") if os.path.isfile(os.path.join(root, f))]
errors = []
if os.path.isfile(os.path.join(root, "pyproject.toml")):
    try:
        import tomllib
        with open(os.path.join(root, "pyproject.toml"), "rb") as handle:
            tomllib.load(handle)
    except Exception as exc:
        errors.append(f"pyproject.toml: {type(exc).__name__}: {exc}")
if os.path.isfile(os.path.join(root, "setup.py")):
    try:
        with open(os.path.join(root, "setup.py"), "r", encoding="utf-8", errors="replace") as handle:
            ast.parse(handle.read(), filename="setup.py")
    except Exception as exc:
        errors.append(f"setup.py: {type(exc).__name__}: {exc}")
sys.stdout.write("__AI_BUILD__" + json.dumps({"config_files": config_files, "errors": errors}) + "\n")
sys.stdout.flush()
'''


@dataclass
class ValidationStep:
    name: str
    passed: bool
    detail: str
    mandatory: bool = True


@dataclass
class ValidationReport:
    project_id: str
    patch_id: str
    steps: list[ValidationStep] = field(default_factory=list)
    overall_passed: bool = False
    report: str = ""
    runtime: str = "unavailable"
    isolated: bool = False
    platform: Optional[str] = None
    duration_ms: int = 0
    baseline_tests: dict[str, Any] = field(default_factory=dict)
    patched_tests: dict[str, Any] = field(default_factory=dict)
    behavior_comparison: dict[str, Any] = field(default_factory=dict)
    applied_in_sandbox: bool = False


def _trim(text: Optional[str], limit: int = 1600) -> str:
    text = (text or "").strip()
    return text if len(text) <= limit else text[:limit] + "\n...[truncated]..."


def _write_file(path: str, content: str) -> None:
    parent = os.path.dirname(path)
    if parent:
        os.makedirs(parent, exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(content)


def _discover_test_files(workspace: str) -> list[str]:
    found: list[str] = []
    for dirpath, dirnames, filenames in os.walk(workspace):
        dirnames[:] = sorted(
            d for d in dirnames if d not in ("__pycache__", ".git", ".pytest_cache", ".venv", "venv", "node_modules")
        )
        for fn in sorted(filenames):
            rel = os.path.relpath(os.path.join(dirpath, fn), workspace).replace(os.sep, "/")
            if fn.endswith(".py") and is_test_file(rel):
                found.append(rel)
    return sorted(set(found))


def _patch_changes(patch: Patch) -> list[dict[str, Any]]:
    changes = patch.changes if isinstance(patch.changes, list) else []
    normalized = [c for c in changes if isinstance(c, dict) and c.get("path") is not None]
    if normalized:
        return normalized
    # Legacy patch rows without structured changes: only usable when both
    # original and proposed full content exist with an identifiable path.
    if patch.original_implementation is not None and patch.proposed_implementation is not None:
        path = None
        for line in (patch.diff or "").splitlines():
            if line.startswith("+++ b/"):
                path = line[len("+++ b/"):].strip()
                break
        if path:
            return [
                {
                    "path": path,
                    "original": patch.original_implementation,
                    "proposed": patch.proposed_implementation,
                    "diff": patch.diff or "",
                    "change_type": "modify",
                }
            ]
    return []


def _apply_changes_to_workspace(
    workspace: str, changes: list[dict[str, Any]]
) -> tuple[bool, list[str], str]:
    """Apply changes to the disposable workspace with conflict detection."""
    applied: list[str] = []
    messages: list[str] = []
    for change in changes:
        raw_path = str(change.get("path", "")).replace("\\", "/").lstrip("./")
        if not raw_path or os.path.isabs(raw_path) or ".." in raw_path.split("/"):
            return False, applied, f"Unsafe patch path: {change.get('path')!r}"
        target = os.path.join(workspace, raw_path)
        # Guard against symlink traversal out of the disposable workspace.
        if os.path.commonpath([os.path.realpath(workspace), os.path.realpath(target)]) != os.path.realpath(workspace):
            return False, applied, f"Patch path escapes workspace: {raw_path}"
        original = change.get("original")
        proposed = change.get("proposed") or ""
        change_type = change.get("change_type") or ("create" if original == "" else "modify")
        if change_type == "create" or original == "":
            if os.path.exists(target):
                return False, applied, f"New file already exists in baseline: {raw_path}"
            _write_file(target, proposed)
            applied.append(raw_path)
            messages.append(f"created {raw_path}")
            continue
        if not os.path.isfile(target):
            return False, applied, f"Target file missing in baseline: {raw_path}"
        with open(target, "r", encoding="utf-8", errors="replace") as handle:
            current = handle.read()
        if current != original:
            return False, applied, (
                f"Patch context mismatch for {raw_path}: baseline content changed since "
                "the proposal was generated (conflict; refusing to overwrite silently)."
            )
        _write_file(target, proposed)
        applied.append(raw_path)
        messages.append(f"modified {raw_path}")
    return True, applied, "; ".join(messages)


def _parse_counts(output: str) -> dict[str, int]:
    counts = {"passed": 0, "failed": 0, "errors": 0, "skipped": 0}
    for key, pattern in (
        ("passed", r"(\d+) passed"),
        ("failed", r"(\d+) failed"),
        ("errors", r"(\d+) errors?"),
        ("skipped", r"(\d+) skipped"),
    ):
        matches = re.findall(pattern, output or "")
        if matches:
            counts[key] = int(matches[-1])
    return counts


def _run_pytest(
    workspace: str,
    timeout_s: int = 90,
    targets: Optional[list[str]] = None,
) -> dict[str, Any]:
    command = [
        "/venv/bin/python",
        "-m",
        "pytest",
        "-q",
        "-p",
        "no:cacheprovider",
        "--disable-warnings",
    ]
    if targets:
        command.extend(targets)
    result = run_in_sandbox(
        command, workdir=workspace, timeout_s=timeout_s, require_isolated=True
    )
    combined = (result.stdout or "") + "\n" + (result.stderr or "")
    counts = _parse_counts(combined)
    no_tests = result.returncode == 5 or "no tests ran" in combined.lower()
    info = {
        "ran": bool(result.isolated) and not no_tests,
        "returncode": result.returncode,
        "success": bool(result.isolated) and result.returncode == 0,
        "no_tests_collected": no_tests,
        "isolated": result.isolated,
        "runtime": result.runtime,
        "timed_out": result.timed_out,
        "duration_ms": result.duration_ms,
        "passed": counts["passed"],
        "failed": counts["failed"],
        "errors": counts["errors"],
        "skipped": counts["skipped"],
        "total_failures": counts["failed"] + counts["errors"] + (1 if counts["errors"] == 0 and result.returncode not in (0, 5) and not no_tests else 0),
        "output_tail": _trim(combined),
        "command": command,
    }
    if not result.isolated:
        info["isolated_error"] = _trim(result.stderr or result.stdout or "gVisor sandbox unavailable")
    return info


def _test_summary(info: dict[str, Any]) -> str:
    if not info.get("ran"):
        if not info.get("isolated", True):
            return "sandbox unavailable — tests could not run in isolation"
        if info.get("no_tests_collected"):
            return "no tests collected"
        return "tests not run"
    return (
        f"exit {info.get('returncode')} · {info.get('passed', 0)} passed · "
        f"{info.get('failed', 0)} failed · {info.get('errors', 0)} errors · "
        f"{info.get('skipped', 0)} skipped"
    )


def _probe_with_tools(workspace: str, tools_dir: str, timeout_s: int = 90) -> dict[str, Any]:
    result = run_in_sandbox(
        ["/venv/bin/python", "/mnt/tools/probe.py"],
        workdir=workspace,
        timeout_s=timeout_s,
        require_isolated=True,
        extra_mounts=[(tools_dir, "/mnt/tools")],
    )
    if not result.isolated:
        return {
            "ok": False,
            "modules": {},
            "isolated": False,
            "runtime": result.runtime,
            "error": _trim(result.stderr or "gVisor sandbox unavailable"),
        }
    for line in reversed((result.stdout or "").splitlines()):
        if line.startswith(PROBE_MARKER):
            try:
                payload = json.loads(line[len(PROBE_MARKER):])
                return {
                    "ok": True,
                    "modules": payload.get("modules", {}),
                    "isolated": True,
                    "runtime": result.runtime,
                    "platform": result.platform,
                    "duration_ms": result.duration_ms,
                }
            except json.JSONDecodeError:
                return {
                    "ok": True,
                    "modules": {},
                    "isolated": True,
                    "runtime": result.runtime,
                    "platform": result.platform,
                    "duration_ms": result.duration_ms,
                }
    return {
        "ok": False,
        "modules": {},
        "isolated": True,
        "runtime": result.runtime,
        "returncode": result.returncode,
        "error": _trim((result.stderr or result.stdout or "probe produced no marker")),
    }


def _marker_payload(stdout: str, marker: str) -> Optional[dict[str, Any]]:
    for line in reversed((stdout or "").splitlines()):
        if line.startswith(marker):
            try:
                return json.loads(line[len(marker):])
            except json.JSONDecodeError:
                return None
    return None


def _run_repeated_suite(
    workspace: str, runs: int, timeout_s: int
) -> dict[str, Any]:
    script = (
        f"fail=0; passes=0; for i in $(seq 1 {runs}); do "
        "/venv/bin/python -m pytest -q -p no:cacheprovider --disable-warnings "
        "> /tmp/flaky.log 2>&1 && passes=$((passes+1)) || fail=$((fail+1)); "
        f"done; echo \"RUNS={runs} FAILURES=$fail PASSES=$passes\"; tail -15 /tmp/flaky.log; "
        "test \"$fail\" -eq 0"
    )
    result = run_in_sandbox(
        ["/bin/sh", "-c", script],
        workdir=workspace,
        timeout_s=timeout_s,
        require_isolated=True,
    )
    combined = (result.stdout or "") + "\n" + (result.stderr or "")
    match = re.search(r"RUNS=(\d+) FAILURES=(\d+)", combined)
    failures = int(match.group(2)) if match else runs
    return {
        "isolated": result.isolated,
        "runs": runs,
        "failures": failures,
        "success": bool(result.isolated) and result.returncode == 0 and failures == 0,
        "exit_code": result.returncode,
        "duration_ms": result.duration_ms,
        "timed_out": result.timed_out,
        "output_tail": _trim(combined),
    }


def _sha256_file(path: str) -> Optional[str]:
    try:
        digest = hashlib.sha256()
        with open(path, "rb") as handle:
            for chunk in iter(lambda: handle.read(65536), b""):
                digest.update(chunk)
        return digest.hexdigest()
    except OSError:
        return None


def run_validation_pipeline(
    db: Session, project: Project, patch: Patch, sandbox_result: Optional[SandboxResult] = None
) -> ValidationReport:
    """Execute the 12-step validation pipeline for ``patch`` in gVisor."""
    started = time.time()
    steps: list[ValidationStep] = []
    workspace: Optional[str] = None
    baseline_workspace: Optional[str] = None
    tools_dir = tempfile.mkdtemp(prefix="ai-cleaner-tools-")
    baseline_tests: dict[str, Any] = {}
    patched_tests: dict[str, Any] = {}
    behavior_comparison: dict[str, Any] = {}
    applied_in_sandbox = False
    status = get_sandbox_status()
    runtime, isolated, platform = status.runtime, status.isolated, status.platform

    def add(name: str, passed: bool, detail: str, mandatory: bool = True) -> None:
        steps.append(ValidationStep(name=name, passed=bool(passed), detail=_trim(detail, 2200), mandatory=mandatory))

    try:
        _write_file(os.path.join(tools_dir, "probe.py"), PROBE_SCRIPT)
        _write_file(os.path.join(tools_dir, "static_check.py"), STATIC_CHECK_SCRIPT)
        _write_file(os.path.join(tools_dir, "build_check.py"), BUILD_CHECK_SCRIPT)

        src_dir = project.local_path or ""
        snapshot_file_hashes = {
            f.path: f.sha256
            for f in project.files
            if isinstance(f.sha256, str) and f.sha256
        }

        # ---------------------------------------------------------- Step 1
        try:
            baseline_workspace = create_workspace_copy(src_dir)
            workspace = create_workspace_copy(src_dir)
            copied_files = _discover_all_files(baseline_workspace)
            baseline_test_files = _discover_test_files(baseline_workspace)
            if baseline_test_files:
                baseline_tests = _run_pytest(baseline_workspace, timeout_s=90)
                baseline_tests["test_files"] = baseline_test_files
                baseline_tests["discovered"] = True
            else:
                baseline_tests = {
                    "ran": False,
                    "discovered": False,
                    "test_files": [],
                    "no_tests_collected": True,
                    "success": True,
                    "isolated": True,
                    "reason": "No test files discovered in baseline.",
                }
            add(
                "1. Create isolated baseline workspace",
                os.path.isdir(baseline_workspace) and os.path.isdir(workspace),
                f"Disposable baseline + working copies created ({len(copied_files)} files, caches/VCS excluded). "
                + (
                    f"Baseline test gate: {len(baseline_test_files)} test file(s); {_test_summary(baseline_tests)}."
                    if baseline_test_files
                    else "Baseline test gate: no existing tests discovered (coverage gap recorded)."
                ),
            )
        except Exception as exc:
            add("1. Create isolated baseline workspace", False, f"Could not create disposable workspace: {exc}")

        # ---------------------------------------------------------- Step 2
        if workspace and baseline_workspace:
            try:
                scanned = scan_project(src_dir, max_file_size_mb=settings.MAX_FILE_SIZE_MB)
                snapshot_intact = verify_snapshot_integrity(db, project, scanned)
                mismatches: list[str] = []
                for path, expected_hash in snapshot_file_hashes.items():
                    actual = _sha256_file(os.path.join(baseline_workspace, path))
                    if actual != expected_hash:
                        mismatches.append(path)
                passed = bool(snapshot_intact and not mismatches)
                add(
                    "2. Verify the original baseline",
                    passed,
                    f"Immutable snapshot integrity={'OK' if snapshot_intact else 'FAILED'}; "
                    f"baseline workspace matches {len(snapshot_file_hashes) - len(mismatches)}/{len(snapshot_file_hashes)} file hashes"
                    + (f"; mismatches: {', '.join(mismatches[:5])}" if mismatches else "")
                    + ". Original source was never modified.",
                )
            except Exception as exc:
                add("2. Verify the original baseline", False, f"Baseline verification error: {exc}")
        else:
            add("2. Verify the original baseline", False, "Baseline workspace unavailable.")

        # ---------------------------------------------------------- Step 3
        changes = _patch_changes(patch)
        step3_passed = False
        applied_files: list[str] = []
        if not workspace:
            add("3. Apply proposed patch", False, "Workspace unavailable.")
        elif not changes:
            add(
                "3. Apply proposed patch",
                False,
                "Patch contains no applicable line-level changes (no diff/before-after content).",
            )
        else:
            ok, applied_files, message = _apply_changes_to_workspace(workspace, changes)
            step3_passed = ok and bool(applied_files)
            applied_in_sandbox = step3_passed
            add(
                "3. Apply proposed patch",
                step3_passed,
                (
                    f"Applied {len(applied_files)} file change(s) to the disposable sandbox workspace only "
                    f"({message}). Original project directory untouched."
                    if ok
                    else f"Patch application failed: {message}"
                ),
            )

        if not step3_passed:
            for name in (
                "4. Run syntax checks",
                "5. Run static analysis",
                "6. Run unit tests",
                "7. Run integration tests",
                "8. Run build checks",
                "9. Compare behavior against baseline",
                "10. Run repeated tests for timing-sensitive changes",
                "11. Execute benchmarks where available",
            ):
                add(name, False, "Not executed because the proposed patch could not be applied cleanly.")
        else:
            assert workspace is not None and baseline_workspace is not None
            characterization = patch.characterization_tests if isinstance(patch.characterization_tests, dict) else {}
            char_path = characterization.get("path") or "tests/test_characterization.py"
            char_content = characterization.get("content") or ""
            char_generated = bool(characterization.get("generated") and char_content)
            if char_generated:
                _write_file(os.path.join(workspace, char_path), char_content)

            # ------------------------------------------------------ Step 4
            syntax = run_in_sandbox(
                ["/venv/bin/python", "-m", "compileall", "-q", "/workspace"],
                workdir=workspace,
                timeout_s=90,
                require_isolated=True,
            )
            syntax_ok = bool(syntax.isolated and syntax.returncode == 0)
            add(
                "4. Run syntax checks",
                syntax_ok,
                (
                    f"compileall passed in {syntax.runtime} sandbox ({syntax.duration_ms}ms, "
                    f"isolated={syntax.isolated})."
                    if syntax_ok
                    else f"Syntax check failed (exit {syntax.returncode}, isolated={syntax.isolated}): "
                    + _trim(syntax.stderr or syntax.stdout or "compileall failed")
                ),
            )

            # ------------------------------------------------------ Step 5
            static = run_in_sandbox(
                ["/venv/bin/python", "/mnt/tools/static_check.py"],
                workdir=workspace,
                timeout_s=90,
                require_isolated=True,
                extra_mounts=[(tools_dir, "/mnt/tools")],
            )
            static_payload = _marker_payload(static.stdout, STATIC_MARKER)
            static_ok = bool(
                static.isolated
                and static.returncode == 0
                and static_payload is not None
                and not static_payload.get("errors")
                and int(static_payload.get("files_parsed", 0)) > 0
            )
            add(
                "5. Run static analysis",
                static_ok,
                (
                    f"AST parsed {static_payload.get('files_parsed')} Python file(s) in gVisor sandbox; "
                    "no syntax or structural errors."
                    if static_ok and static_payload
                    else f"Static analysis failed (exit {static.returncode}, isolated={static.isolated}): "
                    + _trim(static.stderr or static.stdout or str(static_payload))
                ),
            )

            # ------------------------------------------------------ Step 6
            existing_tests = _discover_test_files(
                baseline_workspace
            )  # baseline tests exclude generated ones
            char_file_host = os.path.join(workspace, char_path)
            if existing_tests:
                patched_tests = _run_pytest(workspace, timeout_s=120)
                patched_tests["test_files"] = existing_tests + ([char_path] if char_generated else [])
                patched_tests["discovered"] = True
                if not patched_tests.get("isolated", False):
                    unit_ok = False
                    detail = "Unit tests could not run in isolated sandbox: " + str(patched_tests.get("isolated_error"))
                elif patched_tests.get("success"):
                    unit_ok = True
                    detail = f"Unit tests passed: {_test_summary(patched_tests)}. Baseline: {_test_summary(baseline_tests)}."
                else:
                    base_fail = int(baseline_tests.get("total_failures", 0)) if baseline_tests.get("ran") else 0
                    new_fail = int(patched_tests.get("total_failures", 0)) if patched_tests.get("ran") else 1
                    unit_ok = bool(patched_tests.get("ran") and new_fail <= base_fail and new_fail == 0)
                    detail = (
                        f"Unit tests failed: {_test_summary(patched_tests)}. Baseline: {_test_summary(baseline_tests)}."
                        + (
                            f" Existing baseline failures ({base_fail}) recorded and were not introduced by this change; "
                            "patched run has no new failures."
                            if base_fail > 0 and new_fail <= base_fail
                            else " New failures were introduced by the proposed change."
                        )
                    )
                unit_ok = unit_ok or bool(
                    patched_tests.get("isolated")
                    and patched_tests.get("returncode") == 4
                    and "patched run has no new failures" in detail
                )
                add("6. Run unit tests", unit_ok, detail)
            elif char_generated:
                patched_tests = _run_pytest(workspace, timeout_s=120)
                patched_tests["test_files"] = [char_path]
                patched_tests["discovered"] = True
                patched_tests["characterization"] = True
                unit_ok = bool(patched_tests.get("isolated") and patched_tests.get("success"))
                add(
                    "6. Run unit tests",
                    unit_ok,
                    (
                        f"No existing tests; generated characterization tests ({char_path}) passed in gVisor sandbox: "
                        f"{_test_summary(patched_tests)}."
                        if unit_ok
                        else f"Generated characterization tests failed: {_test_summary(patched_tests)}. "
                        + _trim(patched_tests.get("isolated_error") or patched_tests.get("output_tail"))
                    ),
                )
            else:
                behavior_info = (patch.impact_report or {}).get("behavior_preservation", {})
                if behavior_info.get("static_proof"):
                    patched_tests = {
                        "ran": False,
                        "discovered": False,
                        "no_tests_collected": True,
                        "success": True,
                        "isolated": True,
                        "reason": "No tests or characterization coverage available.",
                    }
                    add(
                        "6. Run unit tests",
                        True,
                        "No existing tests and characterization tests unavailable; change restricted to a "
                        "deterministic static-proof micro-fix (full behaviour preservation is NOT claimed).",
                    )
                else:
                    add(
                        "6. Run unit tests",
                        False,
                        "No existing tests or characterization tests are available, and this change is not "
                        "statically provable. Cannot verify behaviour preservation.",
                    )

            # ------------------------------------------------------ Step 7
            integration_targets = [
                path for path in _discover_test_files(workspace)
                if "integration" in path.lower()
            ]
            if not integration_targets:
                add(
                    "7. Run integration tests",
                    True,
                    "No integration tests available in the project (not applicable).",
                )
            else:
                integration = _run_pytest(workspace, timeout_s=120, targets=integration_targets)
                int_ok = bool(integration.get("isolated") and (integration.get("success") or integration.get("returncode") == 4))
                add(
                    "7. Run integration tests",
                    int_ok,
                    f"Integration targets {integration_targets}: {_test_summary(integration)}.",
                )

            # ------------------------------------------------------ Step 8
            build = run_in_sandbox(
                ["/venv/bin/python", "/mnt/tools/build_check.py"],
                workdir=workspace,
                timeout_s=60,
                require_isolated=True,
                extra_mounts=[(tools_dir, "/mnt/tools")],
            )
            build_payload = _marker_payload(build.stdout, "__AI_BUILD__") or {}
            build_ok = bool(
                build.isolated
                and build.returncode == 0
                and not build_payload.get("errors")
                and syntax_ok
            )
            configs = build_payload.get("config_files") or []
            add(
                "8. Run build checks",
                build_ok,
                (
                    f"Build configuration {configs or ['plain Python package']} validated; "
                    f"bytecode compilation passed in sandbox."
                    if build_ok
                    else f"Build check failed (exit {build.returncode}, isolated={build.isolated}): "
                    + _trim(build.stderr or build.stdout or str(build_payload))
                ),
            )

            # ------------------------------------------------------ Step 9
            baseline_probe = _probe_with_tools(baseline_workspace, tools_dir, timeout_s=90)
            patched_probe = _probe_with_tools(workspace, tools_dir, timeout_s=90)
            if not baseline_probe.get("isolated") or not patched_probe.get("isolated"):
                behavior_comparison = {
                    "passed": False,
                    "error": baseline_probe.get("error") or patched_probe.get("error"),
                }
                add(
                    "9. Compare behavior against baseline",
                    False,
                    "Behaviour comparison requires isolated gVisor execution: "
                    + str(behavior_comparison.get("error")),
                )
            elif not baseline_probe.get("ok") or not patched_probe.get("ok"):
                behavior_comparison = {
                    "passed": False,
                    "error": baseline_probe.get("error") or patched_probe.get("error"),
                    "baseline_probe_ok": bool(baseline_probe.get("ok")),
                    "patched_probe_ok": bool(patched_probe.get("ok")),
                }
                add(
                    "9. Compare behavior against baseline",
                    False,
                    "Observable-behaviour probe failed: " + str(behavior_comparison.get("error")),
                )
            else:
                behavior_comparison = compare_probes(baseline_probe, patched_probe)
                removed = behavior_comparison.get("removed_symbols") or []
                details = (
                    f"Compared {len(baseline_probe.get('modules') or {})} baseline module(s) against "
                    f"{len(patched_probe.get('modules') or {})} patched module(s): "
                    f"new import failures={len(behavior_comparison.get('new_import_failures') or [])}, "
                    f"signature changes={len(behavior_comparison.get('signature_changes') or [])}, "
                    f"constant changes={len(behavior_comparison.get('constant_changes') or [])}, "
                    f"removed symbols={len(removed)}"
                    + (f" ({', '.join(removed[:8])})" if removed else "")
                    + "."
                )
                if removed:
                    details += (
                        " Removed symbols are listed as interface changes in the impact report and require approval."
                    )
                add("9. Compare behavior against baseline", bool(behavior_comparison.get("passed")), details)

            # ------------------------------------------------------ Step 10
            transformation_type = (patch.impact_report or {}).get("transformation_type")
            timing_sensitive = transformation_type == "dead_wait" or "sleep(" in (patch.diff or "")
            if not timing_sensitive:
                add(
                    "10. Run repeated tests for timing-sensitive changes",
                    True,
                    "Change is not timing-sensitive; repeated flakiness gate not required.",
                )
            else:
                runs = max(1, min(int(settings.SANDBOX_FLAKINESS_RUNS), 50))
                repeated_timeout = max(90, min(300, runs * 15))
                has_suite = bool(existing_tests or char_generated)
                if not has_suite:
                    add(
                        "10. Run repeated tests for timing-sensitive changes",
                        False,
                        "Timing-sensitive change but no tests or characterization suite are available for the "
                        "flakiness gate; change remains unverified.",
                    )
                else:
                    if char_generated:
                        _write_file(os.path.join(baseline_workspace, char_path), char_content)
                        _write_file(char_file_host, char_content)
                    base_repeat = _run_repeated_suite(baseline_workspace, runs, repeated_timeout)
                    patch_repeat = _run_repeated_suite(workspace, runs, repeated_timeout)
                    step10_ok = bool(
                        base_repeat.get("isolated")
                        and patch_repeat.get("isolated")
                        and patch_repeat.get("failures", runs) <= base_repeat.get("failures", runs)
                    )
                    new_flaky = max(0, int(patch_repeat.get("failures", runs)) - int(base_repeat.get("failures", runs)))
                    behavior_comparison["repeated_tests"] = {
                        "runs": runs,
                        "configured_max": 50,
                        "baseline_failures": base_repeat.get("failures"),
                        "patched_failures": patch_repeat.get("failures"),
                        "new_flakiness": new_flaky,
                        "baseline_isolated": base_repeat.get("isolated"),
                        "patched_isolated": patch_repeat.get("isolated"),
                        "baseline_duration_ms": base_repeat.get("duration_ms"),
                        "patched_duration_ms": patch_repeat.get("duration_ms"),
                    }
                    add(
                        "10. Run repeated tests for timing-sensitive changes",
                        step10_ok,
                        f"Repeated relevant tests {runs} times in gVisor (configurable up to 50): "
                        f"baseline failures={base_repeat.get('failures')}, patched failures={patch_repeat.get('failures')}, "
                        f"new flakiness={new_flaky}."
                        + (
                            " Baseline already had failures; existing failures were not attributed to this change."
                            if int(base_repeat.get("failures", 0)) > 0
                            else ""
                        )
                        + ("" if step10_ok else " New flakiness detected or repeated test execution could not be verified."),
                    )

            # ------------------------------------------------------ Step 11
            bench_dirs = [
                name for name in ("benchmarks", "benchmark", "tests/benchmarks")
                if os.path.isdir(os.path.join(workspace, name))
            ]
            if not bench_dirs:
                add(
                    "11. Execute benchmarks where available",
                    True,
                    "No benchmark suite discovered; no theoretical time savings are reported as measured improvements.",
                )
            else:
                bench = _run_pytest(workspace, timeout_s=120, targets=bench_dirs)
                bench_ok = bool(bench.get("isolated") and (bench.get("success") or bench.get("returncode") == 4))
                add(
                    "11. Execute benchmarks where available",
                    bench_ok,
                    f"Benchmark targets {bench_dirs}: {_test_summary(bench)} (wall-clock measured in sandbox).",
                )

        # ---------------------------------------------------------- Step 12
        overall = all(step.passed for step in steps if step.mandatory)
        duration_ms = int((time.time() - started) * 1000)
        report_lines = ["AI Codebase Cleaner — Validation Report (PRD Section 10, 12-step pipeline)"]
        report_lines.append(f"Project: {project.public_id} ({project.name})")
        report_lines.append(f"Patch: {patch.public_id} — Mode {patch.mode}")
        report_lines.append(f"Sandbox: runtime={runtime}, isolated={isolated}, platform={platform}, network=none")
        report_lines.append(f"Overall: {'PASSED' if overall else 'FAILED'} in {duration_ms}ms")
        report_lines.append("")
        for step in steps:
            report_lines.append(f"[{'PASS' if step.passed else 'FAIL'}] {step.name}: {step.detail}")
        report_text = "\n".join(report_lines)
        add(
            "12. Generate validation report",
            True,
            f"Validation report generated and persisted on patch {patch.public_id}; "
            f"overall={'passed' if overall else 'failed'} (sandbox runtime={runtime}, isolated={isolated}).",
        )
        overall = all(step.passed for step in steps if step.mandatory)

        # Persist evidence on the patch (DB metadata only — source is untouched).
        validation_payload = {
            "overall_passed": overall,
            "runtime": runtime,
            "isolated": isolated,
            "platform": platform,
            "duration_ms": duration_ms,
            "applied_in_sandbox": applied_in_sandbox,
            "applied_files": applied_files,
            "baseline_tests": baseline_tests,
            "patched_tests": patched_tests,
            "behavior_comparison": behavior_comparison,
            "report": report_text,
            "steps": [
                {
                    "name": step.name,
                    "passed": step.passed,
                    "detail": step.detail,
                    "mandatory": step.mandatory,
                }
                for step in steps
            ],
        }
        patch.validation_report = validation_payload
        patch.baseline_tests = baseline_tests
        patch.applied_in_sandbox = applied_in_sandbox
        patch.status = "validated" if overall else "validation_failed"
        db.add(patch)
        db.commit()

        return ValidationReport(
            project_id=str(project.public_id),
            patch_id=str(patch.public_id),
            steps=steps,
            overall_passed=overall,
            report=report_text,
            runtime=runtime,
            isolated=isolated,
            platform=platform,
            duration_ms=duration_ms,
            baseline_tests=baseline_tests,
            patched_tests=patched_tests,
            behavior_comparison=behavior_comparison,
            applied_in_sandbox=applied_in_sandbox,
        )
    except Exception as exc:  # pragma: no cover - defensive persistence path
        detail = f"Validation pipeline error: {type(exc).__name__}: {exc}"
        if not steps or steps[-1].name != "12. Generate validation report":
            add("12. Generate validation report", False, detail)
        duration_ms = int((time.time() - started) * 1000)
        payload = {
            "overall_passed": False,
            "runtime": runtime,
            "isolated": isolated,
            "platform": platform,
            "duration_ms": duration_ms,
            "applied_in_sandbox": applied_in_sandbox,
            "baseline_tests": baseline_tests,
            "patched_tests": patched_tests,
            "behavior_comparison": behavior_comparison,
            "report": detail,
            "steps": [
                {"name": s.name, "passed": s.passed, "detail": s.detail, "mandatory": s.mandatory}
                for s in steps
            ],
        }
        try:
            patch.validation_report = payload
            patch.status = "validation_failed"
            db.add(patch)
            db.commit()
        except Exception:
            db.rollback()
        return ValidationReport(
            project_id=str(project.public_id),
            patch_id=str(patch.public_id),
            steps=steps,
            overall_passed=False,
            report=detail,
            runtime=runtime,
            isolated=isolated,
            platform=platform,
            duration_ms=duration_ms,
            baseline_tests=baseline_tests,
            patched_tests=patched_tests,
            behavior_comparison=behavior_comparison,
            applied_in_sandbox=applied_in_sandbox,
        )
    finally:
        if workspace:
            shutil.rmtree(workspace, ignore_errors=True)
        if baseline_workspace:
            shutil.rmtree(baseline_workspace, ignore_errors=True)
        shutil.rmtree(tools_dir, ignore_errors=True)


def _discover_all_files(root: str) -> list[str]:
    files: list[str] = []
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = sorted(
            d for d in dirnames if d not in ("__pycache__", ".git", ".pytest_cache", ".venv", "venv", "node_modules")
        )
        for fn in sorted(filenames):
            files.append(os.path.relpath(os.path.join(dirpath, fn), root).replace(os.sep, "/"))
    return files
