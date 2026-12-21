"""Dependency extraction from requirements.txt, setup.py, pyproject.toml, Pipfile.

PRD Section 3 / BUILD_PLAN Phase 1: discover direct dependencies.
Manifest files are read but never executed (setup.py is regex-parsed only).
"""

from __future__ import annotations

import configparser
import os
import re
from dataclasses import dataclass, field


@dataclass
class DependencyResult:
    requirements_txt: list[str] = field(default_factory=list)
    setup_py: list[str] = field(default_factory=list)
    pyproject_toml: list[str] = field(default_factory=list)
    pipfile: list[str] = field(default_factory=list)
    all_dependencies: list[str] = field(default_factory=list)
    files_found: list[str] = field(default_factory=list)


_REQ_NAME = re.compile(r"^\s*([A-Za-z0-9_.\-]+)")


def _normalize(items: list[str]) -> list[str]:
    out: list[str] = []
    for item in items:
        item = item.strip().strip("\"'")
        m = _REQ_NAME.match(item)
        if m:
            out.append(m.group(1))
    return out


def _parse_requirements_txt(content: str) -> list[str]:
    deps: list[str] = []
    for line in content.splitlines():
        line = line.strip()
        if not line or line.startswith("#") or line.startswith("-"):
            continue
        # Drop environment markers and inline comments.
        line = re.split(r"\s*;\s*|#", line)[0].strip()
        # Drop extras like pkg[extra].
        line = re.sub(r"\s*\[.*\]\s*$", "", line)
        m = _REQ_NAME.match(line)
        if m:
            deps.append(m.group(1))
    return deps


def _parse_pyproject_toml(content: str) -> list[str]:
    deps: list[str] = []
    try:
        import tomllib  # Python 3.11+
    except ModuleNotFoundError:
        tomllib = None

    if tomllib is not None:
        try:
            data = tomllib.loads(content)
        except Exception:
            return deps
        for section in ("project.dependencies", "project.optional-dependencies"):
            cursor = data
            ok = True
            for part in section.split("."):
                if part not in cursor:
                    ok = False
                    break
                cursor = cursor[part]
            if not ok:
                continue
            if isinstance(cursor, dict):
                for extra_deps in cursor.values():
                    if isinstance(extra_deps, list):
                        deps.extend(_normalize(extra_deps))
            elif isinstance(cursor, list):
                deps.extend(_normalize(cursor))
    else:
        for m in re.finditer(r"dependencies\s*=\s*\[(.*?)\]", content, re.S):
            deps.extend(_normalize(re.findall(r'"([^"]+)"', m.group(1))))
    return deps


def _parse_setup_py(content: str) -> list[str]:
    """Naive extraction of install_requires from setup.py (AST, never executed)."""
    deps: list[str] = []
    for m in re.finditer(r"install_requires\s*=\s*\[(.*?)\]", content, re.S):
        body = m.group(1)
        for name_match in re.finditer(r'"([^"]+)"|\'([^\']+)\'', body):
            name = name_match.group(1) or name_match.group(2)
            nm = _REQ_NAME.match(name)
            if nm:
                deps.append(nm.group(1))
    return deps


def _parse_pipfile(content: str) -> list[str]:
    deps: list[str] = []
    config = configparser.ConfigParser()
    try:
        config.read_string(content)
    except Exception:
        return deps
    for section in ("packages", "dev-packages"):
        if config.has_section(section):
            deps.extend(config.options(section))
    return deps


def extract_dependencies(root_path: str) -> DependencyResult:
    """Read dependency manifest files from `root_path` without executing them."""
    result = DependencyResult()

    candidates = {
        "requirements.txt": _parse_requirements_txt,
        "setup.py": _parse_setup_py,
        "pyproject.toml": _parse_pyproject_toml,
        "Pipfile": _parse_pipfile,
    }

    for filename, parser in candidates.items():
        abs_path = os.path.join(root_path, filename)
        if not os.path.isfile(abs_path):
            continue
        try:
            with open(abs_path, "r", encoding="utf-8", errors="replace") as f:
                content = f.read()
        except OSError:
            continue
        result.files_found.append(filename)
        deps = parser(content)
        if filename == "requirements.txt":
            result.requirements_txt = deps
        elif filename == "setup.py":
            result.setup_py = deps
        elif filename == "pyproject.toml":
            result.pyproject_toml = deps
        elif filename == "Pipfile":
            result.pipfile = deps
        result.all_dependencies.extend(deps)

    # De-duplicate preserving order (case-insensitive).
    seen: set[str] = set()
    deduped: list[str] = []
    for dep in result.all_dependencies:
        key = dep.lower()
        if key not in seen:
            seen.add(key)
            deduped.append(dep)
    result.all_dependencies = deduped
    return result
