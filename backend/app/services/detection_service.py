"""Dead-code & dead-wait detection (PRD Sections 7 & 8).

Static reachability analysis assigns confidence levels:
  - High: statically unreachable / unreferenced with no side effects.
  - Medium: no static callers but possible dynamic references (decorated
    functions, pytest tests/fixtures, names in string literals, endpoints).
  - Low: reflection / plugin / dynamic registration (report only).

Dead waits: time.sleep / asyncio.sleep calls are always reported for
human review (needs_human_review) and are never auto-removed.
"""

from __future__ import annotations

import ast
import os
import re
from typing import Optional

from sqlalchemy.orm import Session

from app.models.file import File
from app.models.finding import Finding
from app.models.project import Project
from app.models.symbol import Symbol
from app.services.scanner import is_test_file

CONF_HIGH = "high"
CONF_MEDIUM = "medium"
CONF_LOW = "low"

CLASS_NEEDS_HUMAN_REVIEW = "needs_human_review"

DEAD_WAIT_CALLS = {"time.sleep", "asyncio.sleep", "sleep"}


def _read_source_file(path: str) -> str:
    try:
        with open(path, "r", encoding="utf-8", errors="replace") as f:
            return f.read()
    except OSError:
        return ""


def _resolve_abs_path(file_orm: File, project_local_path: Optional[str]) -> str:
    if file_orm.path and os.path.isabs(file_orm.path):
        return file_orm.path
    if project_local_path:
        return os.path.join(project_local_path, file_orm.path)
    return file_orm.path


def _attr_chain(node: ast.Attribute) -> str:
    parts: list[str] = []
    cur: ast.AST = node
    while isinstance(cur, ast.Attribute):
        parts.append(cur.attr)
        cur = cur.value
    if isinstance(cur, ast.Name):
        parts.append(cur.id)
    parts.reverse()
    return ".".join(parts)


def _collect_referenced_names(source: str) -> set[str]:
    referenced: set[str] = set()
    try:
        tree = ast.parse(source)
    except SyntaxError:
        return referenced
    for node in ast.walk(tree):
        if isinstance(node, ast.Name):
            referenced.add(node.id)
        elif isinstance(node, ast.Attribute):
            referenced.add(node.attr)
    return referenced


def _collect_string_literal_names(source: str) -> set[str]:
    """Identifiers that appear inside string literals (dynamic references)."""
    names: set[str] = set()
    try:
        tree = ast.parse(source)
    except SyntaxError:
        return names
    for node in ast.walk(tree):
        if isinstance(node, ast.Constant) and isinstance(node.value, str):
            names.update(re.findall(r"[A-Za-z_][A-Za-z0-9_]*", node.value))
    return names


def _is_pytest_test_or_fixture(sym: Symbol, file_path: Optional[str]) -> bool:
    decorators = sym.decorators or []
    if any(d.rpartition(".")[2].lower() == "fixture" for d in decorators):
        return True
    if file_path and is_test_file(file_path, "python"):
        if sym.symbol_type == "function" and sym.name.startswith("test"):
            return True
        if sym.symbol_type == "class" and sym.name.startswith("Test"):
            return True
    return False


def detect_dead_code(
    db: Session,
    project: Project,
    symbols_by_file: dict[int, list[Symbol]],
    project_local_path: Optional[str] = None,
) -> list[Finding]:
    """Static reachability: functions/classes with no callers are dead-code candidates."""
    referenced: set[str] = set()
    string_literal_names: set[str] = set()
    files_by_id: dict[int, File] = {}
    for file_id in symbols_by_file:
        file_orm = db.query(File).filter(File.id == file_id).first()
        if file_orm is None:
            continue
        files_by_id[file_id] = file_orm
        source = _read_source_file(_resolve_abs_path(file_orm, project_local_path))
        referenced |= _collect_referenced_names(source)
        string_literal_names |= _collect_string_literal_names(source)

    entry_points = {"main", "app", "manage", "wsgi", "asgi"}
    findings: list[Finding] = []

    for file_id, syms in symbols_by_file.items():
        file_orm = files_by_id.get(file_id)
        file_path = file_orm.path if file_orm is not None else None
        for sym in syms:
            if sym.symbol_type not in ("function", "class"):
                continue
            name = sym.name
            qname = sym.qualified_name
            if name in entry_points or name in referenced or qname in referenced:
                continue  # reachable

            decorators = sym.decorators or []
            has_reflection_hint = any(h in decorators for h in ("plugin", "depends"))
            in_string_literal = name in string_literal_names or (
                qname is not None and qname in string_literal_names
            )
            if has_reflection_hint:
                confidence = CONF_LOW
                classification = None
            elif (
                sym.is_api_endpoint
                or decorators
                or _is_pytest_test_or_fixture(sym, file_path)
                or in_string_literal
            ):
                # Decorated functions, pytest tests/fixtures and names referenced
                # from string literals may be invoked dynamically: never high.
                confidence = CONF_MEDIUM
                classification = None
            else:
                confidence = CONF_HIGH
                classification = None

            findings.append(
                Finding(
                    project_id=project.id,
                    file_id=file_id,
                    line_start=sym.line_start,
                    line_end=sym.line_end,
                    detection_type="dead_code",
                    confidence=confidence,
                    classification=classification,
                    explanation=(
                        f"{sym.symbol_type} '{sym.name}' has no statically identified "
                        "callers or references."
                    ),
                    evidence={
                        "qualified_name": qname,
                        "name": sym.name,
                        "symbol_type": sym.symbol_type,
                        "referenced": False,
                        "analysis_method": "static_reachability",
                    },
                    validation_requirements=[
                        "gVisor sandbox validation (12-step pipeline)",
                        "Characterization tests or existing tests must pass",
                    ],
                    status="reported",
                )
            )

    db.add_all(findings)
    db.commit()
    for f in findings:
        db.refresh(f)
    return findings


def detect_dead_waits(
    db: Session,
    project: Project,
    project_local_path: Optional[str] = None,
) -> list[Finding]:
    """Detect sleep/wait calls and flag every one for human review."""
    findings: list[Finding] = []
    files = (
        db.query(File)
        .filter(File.project_id == project.id, File.is_python == True)  # noqa: E712
        .all()
    )
    for file_orm in files:
        abs_path = _resolve_abs_path(file_orm, project_local_path)
        source = _read_source_file(abs_path)
        if not source:
            continue
        try:
            tree = ast.parse(source)
        except SyntaxError:
            continue

        for node in ast.walk(tree):
            if not isinstance(node, ast.Call):
                continue
            func = node.func
            call_name = None
            if isinstance(func, ast.Name):
                call_name = func.id
            elif isinstance(func, ast.Attribute):
                call_name = _attr_chain(func)
            if call_name not in DEAD_WAIT_CALLS:
                continue

            lineno = node.lineno
            classification = CLASS_NEEDS_HUMAN_REVIEW
            confidence = CONF_MEDIUM
            estimated_delay_ms = None
            if node.args and isinstance(node.args[0], ast.Constant) and isinstance(node.args[0].value, (int, float)):
                estimated_delay_ms = int(float(node.args[0].value) * 1000)
            validation_requirements = [
                "Human review required (sleeps are never auto-removed)",
                "Run relevant test suite in gVisor sandbox",
                "Repeat tests for timing-sensitive change (flakiness gate, up to 50x)",
                "Developer approval required",
            ]
            findings.append(
                Finding(
                    project_id=project.id,
                    file_id=file_orm.id,
                    line_start=lineno,
                    line_end=getattr(node, "end_lineno", lineno),
                    detection_type="dead_wait",
                    confidence=confidence,
                    classification=classification,
                    explanation=(
                        f"Wait call '{call_name}' at line {lineno} needs human review; "
                        "sleeps are never auto-removed."
                    ),
                    estimated_delay_ms=estimated_delay_ms,
                    evidence={
                        "call": call_name,
                        "estimated_delay_ms": estimated_delay_ms,
                        "analysis_method": "ast",
                    },
                    validation_requirements=validation_requirements,
                    status="reported",
                )
            )

    db.add_all(findings)
    db.commit()
    for f in findings:
        db.refresh(f)
    return findings


def detect_micro_fixes(
    db: Session,
    project: Project,
    project_local_path: Optional[str] = None,
) -> list[Finding]:
    """Detect deterministic Mode A micro-fix candidates (unused imports,
    self-assignments, unreachable statements) with minimal proposed diffs.

    Dead waits are reported by ``detect_dead_waits`` and are not duplicated here.
    """
    from app.services.transformation_engine import (
        find_micro_fix_candidates,
        preview_candidate_diff,
    )

    findings: list[Finding] = []
    files = (
        db.query(File)
        .filter(File.project_id == project.id, File.is_python == True)  # noqa: E712
        .all()
    )
    for file_orm in files:
        abs_path = _resolve_abs_path(file_orm, project_local_path)
        source = _read_source_file(abs_path)
        if not source:
            continue
        for candidate in find_micro_fix_candidates(source, file_path=file_orm.path):
            if candidate.detection_type not in (
                "unused_import",
                "self_assignment",
                "unreachable_code",
            ):
                continue
            diff = preview_candidate_diff(file_orm.path, source, candidate)
            findings.append(
                Finding(
                    project_id=project.id,
                    file_id=file_orm.id,
                    line_start=candidate.line_start,
                    line_end=candidate.line_end,
                    detection_type=candidate.detection_type,
                    confidence=CONF_HIGH,
                    classification=None,
                    explanation=candidate.description,
                    evidence={
                        **candidate.evidence,
                        "analysis_method": "ast",
                        "static_proof": candidate.static_proof,
                    },
                    proposed_diff=diff,
                    validation_requirements=[
                        "gVisor sandbox validation (12-step pipeline)",
                        "Syntax check + static analysis + behaviour comparison",
                    ],
                    status="reported",
                )
            )

    db.add_all(findings)
    db.commit()
    for f in findings:
        db.refresh(f)
    return findings
