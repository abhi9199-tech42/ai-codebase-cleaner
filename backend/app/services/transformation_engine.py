"""Deterministic transformation engine (PRD Sections 6, 9, 10 / Phase 3).

Two modification modes, both generating complete before/after diffs:

* **Mode A — micro-fix**: unused imports, self-assignments / no-op
  augmentation, provably unreachable statements, and statically
  unreferenced dead functions/classes (from a detection finding).
  Sleeps/waits are never auto-removed and always require human review.
* **Mode B — structural refactor**: extract top-level classes/functions from a
  module into a dedicated module and re-export them from the original module
  (service extraction / dependency restructuring). Mode B always requires
  explicit developer approval.

Nothing here writes to the original project. Changes are *proposals* stored on
Patch rows and may only be applied to a disposable workspace inside the gVisor
sandbox by the validation pipeline.
"""

from __future__ import annotations

import ast
import difflib
import os
import re
from dataclasses import dataclass, field
from typing import Any, Optional

from sqlalchemy.orm import Session

from app.models.file import File
from app.models.finding import Finding
from app.models.project import Project
from app.services.characterization_service import generate_characterization_tests
from app.services.impact_service import build_impact_report

# ---------------------------------------------------------------------------
# Data structures
# ---------------------------------------------------------------------------


@dataclass
class MicroFixCandidate:
    detection_type: str
    line_start: int
    line_end: int
    description: str
    replacements: list[tuple[int, int, str]] = field(default_factory=list)
    evidence: dict[str, Any] = field(default_factory=dict)
    static_proof: bool = True
    behavioral_uncertainty: int = 5
    removed_symbols: list[dict[str, Any]] = field(default_factory=list)
    added_symbols: list[dict[str, Any]] = field(default_factory=list)
    public_api_change: bool = False


@dataclass
class FileChange:
    path: str
    original: str
    proposed: str
    diff: str
    change_type: str = "modify"  # modify | create

    def to_dict(self) -> dict[str, Any]:
        return {
            "path": self.path,
            "original": self.original,
            "proposed": self.proposed,
            "diff": self.diff,
            "change_type": self.change_type,
        }


@dataclass
class TransformationProposal:
    mode: str
    description: str
    changes: list[FileChange]
    affected_components: list[str]
    static_proof: bool
    removed_symbols: list[dict[str, Any]] = field(default_factory=list)
    added_symbols: list[dict[str, Any]] = field(default_factory=list)
    moved_symbols: list[dict[str, Any]] = field(default_factory=list)
    public_api_change: bool = False
    transformation_type: str = "micro_fix"
    behavioral_uncertainty_hint: int = 10
    architecture: Optional[dict[str, Any]] = None
    finding_id: Optional[int] = None
    impact_report: dict[str, Any] = field(default_factory=dict)
    risk_score: int = 0
    risk_classification: str = "low"
    approval_required: bool = False
    risk_factors: dict[str, Any] = field(default_factory=dict)
    characterization_tests: dict[str, Any] = field(default_factory=dict)

    @property
    def diff(self) -> str:
        return "".join(change.diff for change in self.changes)

    @property
    def original_implementation(self) -> Optional[str]:
        return self.changes[0].original if self.changes else None

    @property
    def proposed_implementation(self) -> Optional[str]:
        return self.changes[0].proposed if self.changes else None


# ---------------------------------------------------------------------------
# AST / source helpers
# ---------------------------------------------------------------------------


def _line_offsets(source: str) -> list[int]:
    offsets = [0]
    for index, char in enumerate(source):
        if char == "\n":
            offsets.append(index + 1)
    return offsets


def _line_span(source: str, start_line: int, end_line: int) -> tuple[int, int]:
    offsets = _line_offsets(source)
    start = offsets[max(0, min(start_line - 1, len(offsets) - 1))]
    if end_line < len(offsets):
        end = offsets[end_line]
    else:
        end = len(source)
    return start, end


def _definition_span(node: ast.AST) -> tuple[int, int]:
    start = getattr(node, "lineno", 1)
    for dec in getattr(node, "decorator_list", []) or []:
        start = min(start, getattr(dec, "lineno", start))
    end = getattr(node, "end_lineno", getattr(node, "lineno", start)) or start
    return start, end


def _source_segment(source: str, node: ast.AST) -> str:
    segment = ast.get_source_segment(source, node)
    if segment is not None:
        return segment
    start_line, end_line = _definition_span(node)
    start, end = _line_span(source, start_line, end_line)
    return source[start:end]


def _apply_replacements(source: str, replacements: list[tuple[int, int, str]]) -> str:
    result = source
    for start, end, text in sorted(replacements, key=lambda item: item[0], reverse=True):
        result = result[:start] + text + result[end:]
    return result


def _iter_blocks(node: ast.AST):
    """Yield (parent, attr, statement_list) for every statement block."""
    for attr in ("body", "orelse", "finalbody"):
        block = getattr(node, attr, None)
        if (
            isinstance(block, list)
            and block
            and all(isinstance(stmt, ast.stmt) for stmt in block)
        ):
            yield node, attr, block
    for child in ast.iter_child_nodes(node):
        yield from _iter_blocks(child)


def _parent_block_map(tree: ast.AST) -> dict[int, tuple[list[ast.stmt], ast.AST, str]]:
    mapping: dict[int, tuple[list[ast.stmt], ast.AST, str]] = {}
    for parent, attr, block in _iter_blocks(tree):
        for stmt in block:
            mapping[id(stmt)] = (block, parent, attr)
    return mapping


def _deletion_for_nodes(
    source: str,
    nodes: list[ast.stmt],
    block: list[ast.stmt],
) -> tuple[int, int, str]:
    """Build a replacement deleting ``nodes`` from ``block`` safely."""
    first_line = min(getattr(n, "lineno", 1) for n in nodes)
    last_line = max(getattr(n, "end_lineno", getattr(n, "lineno", 1)) or first_line for n in nodes)
    # Include decorators of removed definitions.
    for n in nodes:
        start, _ = _definition_span(n)
        first_line = min(first_line, start)
    start_off, end_off = _line_span(source, first_line, last_line)
    removed_ids = {id(n) for n in nodes}
    remaining = [s for s in block if id(s) not in removed_ids]
    if not remaining:
        lines = source.splitlines(keepends=True)
        line = lines[first_line - 1] if 0 <= first_line - 1 < len(lines) else ""
        indent = line[: len(line) - len(line.lstrip(" \t"))]
        return start_off, end_off, indent + "pass\n"
    return start_off, end_off, ""


def _attr_chain(node: ast.AST) -> str:
    parts: list[str] = []
    current = node
    while isinstance(current, ast.Attribute):
        parts.append(current.attr)
        current = current.value
    if isinstance(current, ast.Name):
        parts.append(current.id)
    parts.reverse()
    return ".".join(parts)


def _same_expr(left: ast.AST, right: ast.AST) -> bool:
    """Compare two expressions ignoring ``Load``/``Store`` context markers."""
    if isinstance(left, ast.Name) and isinstance(right, ast.Name):
        return left.id == right.id
    if isinstance(left, ast.Attribute) and isinstance(right, ast.Attribute):
        return left.attr == right.attr and _same_expr(left.value, right.value)
    if isinstance(left, ast.Subscript) and isinstance(right, ast.Subscript):
        return _same_expr(left.value, right.value) and ast.dump(left.slice) == ast.dump(right.slice)
    return ast.dump(left) == ast.dump(right)


def _used_names(tree: ast.AST) -> set[str]:
    used: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Load):
            used.add(node.id)
        if isinstance(node, ast.Assign):
            for target in node.targets:
                if isinstance(target, ast.Name) and target.id == "__all__":
                    if isinstance(node.value, (ast.List, ast.Tuple)):
                        for elt in node.value.elts:
                            if isinstance(elt, ast.Constant) and isinstance(elt.value, str):
                                used.add(elt.value)
    return used


def _names_from_annotations(tree: ast.AST) -> set[str]:
    """Collect identifiers referenced from string annotations.

    String annotations (e.g. ``def f() -> "User"``) are resolved against module
    globals at runtime by ``typing.get_type_hints`` and frameworks, so an import
    they reference must never be treated as unused.
    """
    names: set[str] = set()

    def _add_strings(node: ast.AST) -> None:
        for sub in ast.walk(node):
            if isinstance(sub, ast.Constant) and isinstance(sub.value, str):
                names.update(re.findall(r"[A-Za-z_][A-Za-z0-9_]*", sub.value))

    type_alias = getattr(ast, "TypeAlias", None)
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            if node.returns is not None:
                _add_strings(node.returns)
            args = node.args
            annotated = list(args.posonlyargs) + list(args.args) + list(args.kwonlyargs)
            if args.vararg is not None:
                annotated.append(args.vararg)
            if args.kwarg is not None:
                annotated.append(args.kwarg)
            for arg in annotated:
                if arg.annotation is not None:
                    _add_strings(arg.annotation)
        elif isinstance(node, ast.AnnAssign) and node.annotation is not None:
            _add_strings(node.annotation)
        elif type_alias is not None and isinstance(node, type_alias):
            _add_strings(node.value)
    return names


def _imports_must_be_kept(stmt: ast.stmt, file_path: Optional[str]) -> bool:
    """Imports that may be re-exports or have import-time side effects."""
    if file_path:
        basename = file_path.replace("\\", "/").rsplit("/", 1)[-1]
        if basename == "__init__.py":
            return True
    if isinstance(stmt, ast.ImportFrom) and stmt.level > 0:
        # Relative imports are commonly package re-exports; be conservative.
        return True
    return False


# ---------------------------------------------------------------------------
# Mode A candidate discovery (pure)
# ---------------------------------------------------------------------------


def find_micro_fix_candidates(
    source: str, file_path: Optional[str] = None
) -> list[MicroFixCandidate]:
    """Deterministically discover safe, minimal micro-fixes in Python source.

    ``file_path`` provides context (e.g. ``__init__.py`` re-exports) so
    ambiguous shapes are left for human review instead of being deleted.
    """
    try:
        tree = ast.parse(source)
    except SyntaxError:
        return []

    candidates: list[MicroFixCandidate] = []
    block_map = _parent_block_map(tree)
    used = _used_names(tree) | _names_from_annotations(tree)

    # 1. Unused module-level imports.
    for stmt in tree.body:
        if not isinstance(stmt, (ast.Import, ast.ImportFrom)):
            continue
        if isinstance(stmt, ast.ImportFrom):
            if stmt.module == "__future__":
                continue
            if any(alias.name == "*" for alias in stmt.names):
                continue
        if _imports_must_be_kept(stmt, file_path):
            continue
        bindings: list[tuple[ast.alias, str]] = []
        for alias in stmt.names:
            if isinstance(stmt, ast.Import):
                binding = alias.asname or alias.name.split(".")[0]
            else:
                binding = alias.asname or alias.name
            bindings.append((alias, binding))

        removable_unused: list[ast.alias] = []
        kept_aliases: list[ast.alias] = []
        for alias, binding in bindings:
            if binding in used:
                kept_aliases.append(alias)
                continue
            # A plain ``import x.y`` executes the submodule (registration,
            # patching, etc.); never remove it automatically.
            if isinstance(stmt, ast.Import) and "." in alias.name:
                kept_aliases.append(alias)
                continue
            removable_unused.append(alias)

        if not removable_unused:
            continue
        unused_names = [alias.asname or alias.name for alias in removable_unused]
        single_line = stmt.lineno == getattr(stmt, "end_lineno", stmt.lineno)
        if not kept_aliases:
            start_off, end_off = _line_span(source, stmt.lineno, stmt.end_lineno)
            replacement = (start_off, end_off, "")
        elif single_line:
            lines = source.splitlines(keepends=True)
            line = lines[stmt.lineno - 1]
            indent = line[: len(line) - len(line.lstrip(" \t"))]
            names = ", ".join(_source_segment(source, alias) for alias in kept_aliases)
            if isinstance(stmt, ast.Import):
                new_line = f"{indent}import {names}\n"
            else:
                dots = "." * stmt.level
                module = stmt.module or ""
                new_line = f"{indent}from {dots}{module} import {names}\n"
            start_off, end_off = _line_span(source, stmt.lineno, stmt.lineno)
            replacement = (start_off, end_off, new_line)
        else:
            # Multi-line import with a mix of used/unused aliases: keep as-is
            # rather than risk a malformed rewrite (report only as candidate
            # if all aliases are unused, handled above).
            continue
        candidates.append(
            MicroFixCandidate(
                detection_type="unused_import",
                line_start=stmt.lineno,
                line_end=getattr(stmt, "end_lineno", stmt.lineno),
                description="Unused import" + ("s" if len(unused_names) > 1 else "") + ": " + ", ".join(unused_names),
                replacements=[replacement],
                evidence={"unused_names": unused_names, "import_type": "from" if isinstance(stmt, ast.ImportFrom) else "import"},
                static_proof=True,
                behavioral_uncertainty=3,
            )
        )

    # 2. Self-assignments / no-op augmented assignments / unreachable blocks.
    for node in ast.walk(tree):
        if isinstance(node, ast.Assign) and len(node.targets) == 1:
            target = node.targets[0]
            if _same_expr(target, node.value):
                if not isinstance(target, ast.Name):
                    # Attribute/subscript self-assignments may invoke a
                    # property setter or __setattr__/__setitem__; leave alone.
                    continue
                info = block_map.get(id(node))
                if info is None:
                    continue
                block, _parent, _attr = info
                replacement = _deletion_for_nodes(source, [node], block)
                expr = _source_segment(source, node).strip().splitlines()[0][:120]
                candidates.append(
                    MicroFixCandidate(
                        detection_type="self_assignment",
                        line_start=node.lineno,
                        line_end=getattr(node, "end_lineno", node.lineno),
                        description=f"Self-assignment '{expr}' has no effect.",
                        replacements=[replacement],
                        evidence={"expression": expr},
                        static_proof=True,
                        behavioral_uncertainty=3,
                    )
                )
        elif isinstance(node, ast.AugAssign):
            value = node.value
            is_noop = (
                isinstance(value, ast.Constant)
                and (
                    (isinstance(node.op, (ast.Add, ast.Sub)) and value.value == 0)
                    or (isinstance(node.op, ast.Mult) and value.value == 1)
                )
            )
            if is_noop:
                if not isinstance(node.target, ast.Name):
                    # No-op augmented attribute/subscript assignment can still
                    # invoke descriptors or __setattr__/__setitem__.
                    continue
                info = block_map.get(id(node))
                if info is None:
                    continue
                block, _parent, _attr = info
                expr = _source_segment(source, node).strip().splitlines()[0][:120]
                candidates.append(
                    MicroFixCandidate(
                        detection_type="self_assignment",
                        line_start=node.lineno,
                        line_end=getattr(node, "end_lineno", node.lineno),
                        description=f"No-op augmented assignment '{expr}' has no effect.",
                        replacements=[_deletion_for_nodes(source, [node], block)],
                        evidence={"expression": expr, "noop_augassign": True},
                        static_proof=True,
                        behavioral_uncertainty=3,
                    )
                )

    seen_unreachable: set[tuple[int, int]] = set()
    for _parent, _attr, block in _iter_blocks(tree):
        for index, stmt in enumerate(block):
            if isinstance(stmt, (ast.Return, ast.Raise, ast.Break, ast.Continue)):
                unreachable = block[index + 1 :]
                if not unreachable:
                    break
                if any(
                    isinstance(sub, (ast.Yield, ast.YieldFrom))
                    for unreachable_stmt in unreachable
                    for sub in ast.walk(unreachable_stmt)
                ):
                    # Removing a yield can change whether the function is a
                    # generator; never auto-delete it.
                    break
                first = unreachable[0]
                last = unreachable[-1]
                key = (first.lineno, getattr(last, "end_lineno", last.lineno) or last.lineno)
                if key in seen_unreachable:
                    break
                seen_unreachable.add(key)
                kind = type(stmt).__name__.lower()
                candidates.append(
                    MicroFixCandidate(
                        detection_type="unreachable_code",
                        line_start=first.lineno,
                        line_end=key[1],
                        description=f"Unreachable statement(s) after {kind} at line {stmt.lineno}.",
                        replacements=[_deletion_for_nodes(source, unreachable, block)],
                        evidence={"terminator": kind, "terminator_line": stmt.lineno},
                        static_proof=True,
                        behavioral_uncertainty=8,
                    )
                )
                break

    candidates.sort(key=lambda c: (c.line_start, c.detection_type))
    return candidates


# ---------------------------------------------------------------------------
# Finding-driven candidate construction
# ---------------------------------------------------------------------------


def _candidate_for_micro_finding(
    source: str, finding: Finding, file_path: Optional[str] = None
) -> MicroFixCandidate:
    candidates = find_micro_fix_candidates(source, file_path=file_path)
    dtype = finding.detection_type
    line = finding.line_start or 0
    for candidate in candidates:
        if candidate.detection_type == dtype and (
            candidate.line_start == line
            or (candidate.line_start <= line <= candidate.line_end)
        ):
            return candidate
    raise ValueError(
        f"Finding '{dtype}' at line {line} no longer matches an applicable micro-fix in source."
    )


def _generic_dead_code_candidate(source: str, finding: Finding) -> MicroFixCandidate:
    """Brace/line-based dead-code removal fallback for non-Python languages (JS/TS, Go, etc.)."""
    lines = source.splitlines(keepends=True)
    start_idx = max(0, (finding.line_start or 1) - 1)
    if start_idx >= len(lines):
        raise ValueError("Dead-code finding line_start is out of range.")

    end_idx = (finding.line_end - 1) if finding.line_end and finding.line_end >= (finding.line_start or 1) else start_idx
    if end_idx == start_idx:
        depth = 0
        seen_brace = False
        for i in range(start_idx, len(lines)):
            for ch in lines[i]:
                if ch == "{":
                    depth += 1
                    seen_brace = True
                elif ch == "}":
                    depth -= 1
            if seen_brace and depth <= 0:
                end_idx = i
                break

    evidence = finding.evidence or {}
    target_name = evidence.get("name") or evidence.get("qualified_name") or "symbol"
    return MicroFixCandidate(
        detection_type="dead_code",
        line_start=start_idx + 1,
        line_end=end_idx + 1,
        description=f"Remove unused symbol '{target_name}' (lines {start_idx + 1}-{end_idx + 1})",
        replacements=[(start_idx + 1, end_idx + 1, "")],
        evidence=evidence,
        static_proof=False,
        behavioral_uncertainty=15,
    )


def _candidate_for_dead_code_finding(source: str, finding: Finding) -> MicroFixCandidate:
    if finding.confidence == "low":
        raise ValueError(
            "Low-confidence dead-code finding (possible dynamic/reflection reference) is not eligible for automatic removal."
        )
    try:
        tree = ast.parse(source)
    except SyntaxError:
        return _generic_dead_code_candidate(source, finding)
    block_map = _parent_block_map(tree)
    evidence = finding.evidence or {}
    target_name = evidence.get("name") or evidence.get("qualified_name") or ""
    target_type = evidence.get("symbol_type")
    target_line = finding.line_start or 0
    for node in ast.walk(tree):
        if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            continue
        node_type = "class" if isinstance(node, ast.ClassDef) else "function"
        if target_name and not target_name.endswith(node.name):
            continue
        if target_type and target_type != node_type:
            continue
        if finding.line_start and node.lineno != finding.line_start:
            continue
        info = block_map.get(id(node))
        if info is None:
            continue
        block, _parent, _attr = info
        is_public = not node.name.startswith("_")
        kind = node_type
        return MicroFixCandidate(
            detection_type="dead_code",
            line_start=_definition_span(node)[0],
            line_end=_definition_span(node)[1],
            description=(
                f"Remove unused {kind} '{node.name}' (no statically identified callers or references)."
            ),
            replacements=[_deletion_for_nodes(source, [node], block)],
            evidence={
                "name": node.name,
                "symbol_type": kind,
                "qualified_name": evidence.get("qualified_name") or node.name,
                "confidence": finding.confidence,
                "source_finding": str(finding.public_id),
            },
            static_proof=(finding.confidence == "high" and not is_public),
            behavioral_uncertainty=45 if is_public else 20,
            removed_symbols=[
                {
                    "name": node.name,
                    "symbol_type": kind,
                    "qualified_name": evidence.get("qualified_name") or node.name,
                    "public": is_public,
                }
            ],
            public_api_change=is_public,
        )
    raise ValueError(
        f"Dead-code finding for '{target_name or target_line}' no longer matches source."
    )


# ---------------------------------------------------------------------------
# Diff / FileChange helpers
# ---------------------------------------------------------------------------


def _unified_diff(path: str, original: str, proposed: str) -> str:
    return "".join(
        difflib.unified_diff(
            original.splitlines(keepends=True),
            proposed.splitlines(keepends=True),
            fromfile=f"a/{path}" if original else "/dev/null",
            tofile=f"b/{path}",
            n=3,
        )
    )


def _make_file_change(path: str, original: str, proposed: str) -> FileChange:
    if not proposed and original:
        raise ValueError(f"Refusing to produce an empty file for {path}")
    return FileChange(
        path=path,
        original=original,
        proposed=proposed,
        diff=_unified_diff(path, original, proposed),
        change_type="modify" if original else "create",
    )


def _read_project_file(project: Project, rel_path: str) -> str:
    base = project.local_path or ""
    full = os.path.join(base, rel_path)
    with open(full, "r", encoding="utf-8", errors="replace") as handle:
        return handle.read()


def _project_python_files(db: Session, project: Project) -> list[File]:
    return (
        db.query(File)
        .filter(File.project_id == project.id, File.is_python == True)  # noqa: E712
        .order_by(File.path.asc())
        .all()
    )


def _candidate_change_from_source(
    path: str, source: str, candidate: MicroFixCandidate
) -> FileChange:
    proposed = _apply_replacements(source, candidate.replacements)
    if proposed == source:
        raise ValueError("Transformation produced no change")
    if path.endswith(".py"):
        try:
            ast.parse(proposed)
        except SyntaxError as exc:
            raise ValueError(f"Generated transformation is not syntactically valid: {exc}") from exc
    return _make_file_change(path, source, proposed)


# ---------------------------------------------------------------------------
# Mode A proposal
# ---------------------------------------------------------------------------


def _finding_file(db: Session, project: Project, finding: Finding) -> Optional[File]:
    if finding.file_id is None:
        return None
    return (
        db.query(File)
        .filter(File.id == finding.file_id, File.project_id == project.id)
        .first()
    )


def _generate_micro_fix_proposal(
    db: Session,
    project: Project,
    finding: Optional[Finding] = None,
    file_id: Optional[int] = None,
) -> TransformationProposal:
    files = _project_python_files(db, project)

    # --- Finding-driven fix ---
    if finding is not None:
        file_orm = _finding_file(db, project, finding)
        if file_orm is None:
            raise ValueError("Finding is not associated with a Python file in this project.")
        source = _read_project_file(project, file_orm.path)
        if finding.detection_type == "dead_code":
            candidate = _candidate_for_dead_code_finding(source, finding)
        elif finding.detection_type == "dead_wait":
            raise ValueError(
                "Wait/sleep findings require human review and are never auto-removed."
            )
        elif finding.detection_type in ("unused_import", "self_assignment", "unreachable_code"):
            candidate = _candidate_for_micro_finding(source, finding, file_path=file_orm.path)
        else:
            raise ValueError(
                f"Finding type '{finding.detection_type}' has no deterministic Mode A micro-fix."
            )
        change = _candidate_change_from_source(file_orm.path, source, candidate)
        affected = [file_orm.path]
        for sym in (candidate.removed_symbols or []) + (candidate.added_symbols or []):
            affected.append(f"{sym.get('symbol_type', 'symbol')}:{sym.get('name', '')}")
        return TransformationProposal(
            mode="A",
            description=finding.explanation or candidate.description,
            changes=[change],
            affected_components=affected,
            static_proof=candidate.static_proof,
            removed_symbols=list(candidate.removed_symbols),
            added_symbols=list(candidate.added_symbols),
            public_api_change=candidate.public_api_change,
            transformation_type=candidate.detection_type,
            behavioral_uncertainty_hint=candidate.behavioral_uncertainty,
            finding_id=finding.id,
        )

    # --- No finding: proactively choose the first eligible micro-fix ---
    ordered: list[File] = []
    if file_id is not None:
        selected = next((f for f in files if f.id == file_id or f.public_id == file_id), None)
        if selected is None:
            raise ValueError("Specified file not found in project.")
        ordered = [selected]
    else:
        ordered = files

    priority = {"unused_import": 0, "self_assignment": 1, "unreachable_code": 2}
    found: list[tuple[int, str, File, str, MicroFixCandidate]] = []
    for file_orm in ordered:
        source = _read_project_file(project, file_orm.path)
        for candidate in find_micro_fix_candidates(source, file_path=file_orm.path):
            found.append((priority.get(candidate.detection_type, 9), file_orm.path, file_orm, source, candidate))
    if not found:
        raise ValueError(
            "No eligible Mode A micro-fix was found. Run detection and select a finding, "
            "or use Mode B for a structural refactor proposal."
        )
    found.sort(key=lambda item: (item[0], item[1], item[4].line_start))
    _prio, _path, file_orm, source, candidate = found[0]
    change = _candidate_change_from_source(file_orm.path, source, candidate)
    return TransformationProposal(
        mode="A",
        description=candidate.description,
        changes=[change],
        affected_components=[file_orm.path],
        static_proof=candidate.static_proof,
        transformation_type=candidate.detection_type,
        behavioral_uncertainty_hint=candidate.behavioral_uncertainty,
    )


# ---------------------------------------------------------------------------
# Mode B proposal (structural refactor: extract a module)
# ---------------------------------------------------------------------------


def _is_endpoint_definition(node: ast.AST) -> bool:
    for dec in getattr(node, "decorator_list", []) or []:
        target = dec.func if isinstance(dec, ast.Call) else dec
        name = _attr_chain(target) if isinstance(target, ast.Attribute) else getattr(target, "id", "")
        suffix = name.rpartition(".")[2].lower()
        prefix = name.rpartition(".")[0].lower()
        if suffix in ("get", "post", "put", "delete", "patch", "head", "options") and prefix in (
            "app",
            "router",
            "api",
            "bp",
            "blueprint",
        ):
            return True
        if suffix == "route":
            return True
    return False


def _module_name_for_path(rel_path: str) -> Optional[str]:
    norm = rel_path.replace("\\", "/")
    if norm.endswith("/__init__.py"):
        parts = norm[: -len("/__init__.py")].split("/")
    elif norm.endswith(".py"):
        parts = norm[:-3].split("/")
    else:
        return None
    if not parts or not all(part.isidentifier() for part in parts):
        return None
    return ".".join(parts)


def _generate_structural_proposal(
    db: Session, project: Project, file_id: Optional[int] = None
) -> TransformationProposal:
    files = [
        f
        for f in _project_python_files(db, project)
        if f.path.split("/")[-1] not in ("__init__.py", "conftest.py")
    ]
    if file_id is not None:
        selected = next((f for f in files if f.id == file_id or f.public_id == file_id), None)
        if selected is None:
            raise ValueError("Specified file not found (or not a refactorable Python module).")
        candidates = [selected]
    else:
        candidates = files

    best: Optional[dict[str, Any]] = None
    for file_orm in candidates:
        source = _read_project_file(project, file_orm.path)
        try:
            tree = ast.parse(source)
        except SyntaxError:
            continue
        definitions: list[ast.AST] = []
        for stmt in tree.body:
            if not isinstance(stmt, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                continue
            if stmt.name.startswith("__") or stmt.name == "main":
                continue
            if _is_endpoint_definition(stmt):
                continue
            definitions.append(stmt)
        if not definitions:
            continue
        classes = sum(1 for d in definitions if isinstance(d, ast.ClassDef))
        score = classes * 3 + len(definitions) + len(source.splitlines()) / 500.0
        if best is None or score > best["score"]:
            best = {
                "score": score,
                "file": file_orm,
                "source": source,
                "tree": tree,
                "definitions": definitions,
            }
    if best is None:
        raise ValueError(
            "No eligible top-level classes/functions were found for a Mode B structural refactor."
        )

    file_orm: File = best["file"]
    source: str = best["source"]
    tree: ast.Module = best["tree"]
    definitions: list[ast.AST] = best["definitions"]

    stem = os.path.splitext(file_orm.path.replace("\\", "/"))[0]
    new_path = f"{stem}_extracted.py"
    new_module = _module_name_for_path(new_path)
    if not new_module:
        raise ValueError(f"Cannot derive an importable module name from {file_orm.path}.")

    # --- Build extracted module source ---
    future_imports: list[str] = []
    other_imports: list[str] = []
    constants: list[str] = []
    for stmt in tree.body:
        if isinstance(stmt, ast.ImportFrom) and stmt.module == "__future__":
            future_imports.append(_source_segment(source, stmt).rstrip())
        elif isinstance(stmt, (ast.Import, ast.ImportFrom)):
            other_imports.append(_source_segment(source, stmt).rstrip())
        elif isinstance(stmt, (ast.Assign, ast.AnnAssign)) and stmt.value is not None:
            if isinstance(stmt, ast.Assign):
                names = [t.id for t in stmt.targets if isinstance(t, ast.Name)]
            else:
                names = [stmt.target.id] if isinstance(stmt.target, ast.Name) else []
            if "__all__" in names or any(
                isinstance(n, (ast.Call, ast.Await, ast.Yield, ast.NamedExpr))
                for n in ast.walk(stmt.value)
            ):
                continue
            constants.append(_source_segment(source, stmt).rstrip())

    extracted_defs: list[str] = []
    for node in definitions:
        start_line, end_line = _definition_span(node)
        start_off, end_off = _line_span(source, start_line, end_line)
        extracted_defs.append(source[start_off:end_off].rstrip())

    parts = [
        f'"""Extracted from ``{file_orm.path}`` by AI Codebase Cleaner (Mode B structural refactor).\n\n'
        "Behaviour is preserved by re-exporting these definitions from the original module.\n"
        '"""'
    ]
    if future_imports:
        parts.append("\n".join(future_imports))
    if other_imports:
        parts.append("\n".join(other_imports))
    if constants:
        parts.append("\n\n".join(constants))
    parts.append("\n\n\n".join(extracted_defs))
    extracted_source = "\n\n".join(part for part in parts if part).rstrip() + "\n"

    # --- Rewrite original module to import/re-export extracted definitions ---
    names = [node.name for node in definitions]
    import_line = f"from {new_module} import " + ", ".join(names) + "\n"
    first_start_line, _ = _definition_span(definitions[0])

    replacements: list[tuple[int, int, str]] = []
    for index, node in enumerate(definitions):
        start_line, end_line = _definition_span(node)
        start_off, end_off = _line_span(source, start_line, end_line)
        replacements.append((start_off, end_off, import_line if index == 0 else ""))
    # If the first extracted definition is preceded by decorators that we removed,
    # the import still lands at the first definition's start offset.
    updated_original = _apply_replacements(source, replacements)
    try:
        ast.parse(updated_original)
    except SyntaxError as exc:  # pragma: no cover - defensive
        raise ValueError(f"Structural rewrite is not syntactically valid: {exc}") from exc
    try:
        ast.parse(extracted_source)
    except SyntaxError as exc:  # pragma: no cover - defensive
        raise ValueError(f"Extracted module is not syntactically valid: {exc}") from exc

    changes = [
        _make_file_change(file_orm.path, source, updated_original),
        _make_file_change(new_path, "", extracted_source),
    ]
    moved = [
        {
            "name": node.name,
            "symbol_type": "class" if isinstance(node, ast.ClassDef) else "function",
            "from": file_orm.path,
            "to": new_path,
        }
        for node in definitions
    ]
    affected = [file_orm.path, new_path] + [
        f"{item['symbol_type']}:{item['name']}" for item in moved
    ]

    diagram_lines = ["graph LR"]
    cls_alias = "ORIG"
    diagram_lines.append(f'  {cls_alias}["{file_orm.path}"]')
    diagram_lines.append(f'  EXT["{new_path}"]')
    diagram_lines.append(f"  {cls_alias} -->|re-exports| EXT")
    for idx, item in enumerate(moved):
        node_id = f"N{idx}"
        label = f"{item['symbol_type']} {item['name']}"
        diagram_lines.append(f'  {node_id}["{label}"]')
        diagram_lines.append(f"  EXT --> {node_id}")
        diagram_lines.append(f"  {cls_alias} --> {node_id}")
    architecture = {
        "format": "mermaid",
        "diagram": "\n".join(diagram_lines),
        "source_module": file_orm.path,
        "extracted_module": new_path,
        "moved_symbols": moved,
        "public_interface_preserved": True,
        "notes": (
            "Original module re-exports every extracted symbol so existing imports keep "
            "working. Internal module globals referenced by extracted definitions are copied "
            "statically; review before approving."
        ),
    }
    return TransformationProposal(
        mode="B",
        description=(
            f"Structural refactor: extract {', '.join(names)} from {file_orm.path} "
            f"into dedicated module {new_path} and re-export from the original module."
        ),
        changes=changes,
        affected_components=affected,
        static_proof=False,
        moved_symbols=moved,
        added_symbols=[
            {"name": item["name"], "symbol_type": item["symbol_type"], "path": new_path}
            for item in moved
        ],
        public_api_change=False,
        transformation_type="service_extraction",
        behavioral_uncertainty_hint=55,
        architecture=architecture,
    )


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------


def preview_candidate_diff(path: str, source: str, candidate: MicroFixCandidate) -> str:
    """Return the minimal unified diff for a candidate without writing files."""
    proposed = _apply_replacements(source, candidate.replacements)
    return _unified_diff(path, source, proposed)


def generate_patch_proposal(
    db: Session,
    project: Project,
    mode: str = "A",
    finding: Optional[Finding] = None,
    file_id: Optional[int] = None,
    description: Optional[str] = None,
) -> TransformationProposal:
    """Generate a complete Mode A/B proposal with impact report and tests."""
    if mode not in ("A", "B"):
        raise ValueError("mode must be A or B")
    if mode == "B":
        if finding is not None:
            raise ValueError("Mode B structural refactors are not generated from detection findings.")
        proposal = _generate_structural_proposal(db, project, file_id=file_id)
    else:
        proposal = _generate_micro_fix_proposal(db, project, finding=finding, file_id=file_id)

    if description:
        proposal.description = f"{description} — {proposal.description}" if description not in proposal.description else description

    # Characterization tests when the baseline has no tests (PRD Section 6).
    characterization = generate_characterization_tests(db, project)
    proposal.characterization_tests = characterization or {}

    # Impact prediction + risk score + approval requirements (all 9 elements).
    impact = build_impact_report(db, project, proposal)
    proposal.impact_report = impact
    proposal.risk_factors = impact["risk"]["factors"]
    proposal.risk_score = impact["risk"]["score"]
    proposal.risk_classification = impact["risk"]["classification"]
    proposal.approval_required = impact["approval"]["required"]
    return proposal


__all__ = [
    "FileChange",
    "MicroFixCandidate",
    "TransformationProposal",
    "find_micro_fix_candidates",
    "preview_candidate_diff",
    "generate_patch_proposal",
]
