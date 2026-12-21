"""File scanner and language detector.

Scans an imported project directory, enumerates source files, detects
languages, flags entry points, and computes content hashes — without
modifying the original project (PRD core principle #2).
"""

from __future__ import annotations

import hashlib
import os
import re
from dataclasses import dataclass, field
from typing import Optional

from app.core.config import settings

# Directories/files to ignore during analysis (PRD Phase 1: file scanning).
IGNORE_DIRS = {
    ".git",
    "__pycache__",
    ".venv",
    "venv",
    "env",
    ".env",
    "node_modules",
    ".mypy_cache",
    ".pytest_cache",
    ".tox",
    "build",
    "dist",
    ".eggs",
    "*.egg-info",
}
IGNORE_FILES = {".pyc", ".pyo", ".pyd", ".DS_Store"}

PYTHON_EXTENSIONS = {".py"}
ENTRY_POINT_NAMES = {"main.py", "app.py", "manage.py", "wsgi.py", "asgi.py"}

# Extension -> language mapping.
EXTENSION_LANGUAGE = {
    ".py": "python",
    ".pyi": "python",
    ".js": "javascript",
    ".jsx": "javascript",
    ".mjs": "javascript",
    ".cjs": "javascript",
    ".ts": "typescript",
    ".tsx": "typescript",
    ".java": "java",
    ".go": "go",
    ".rb": "ruby",
    ".rs": "rust",
    ".c": "c",
    ".h": "c",
    ".cpp": "cpp",
    ".cc": "cpp",
    ".cxx": "cpp",
    ".hpp": "cpp",
    ".hh": "cpp",
    ".json": "json",
    ".yaml": "yaml",
    ".yml": "yaml",
    ".toml": "toml",
    ".cfg": "ini",
    ".ini": "ini",
    ".txt": "text",
    ".md": "markdown",
    ".html": "html",
    ".css": "css",
}

# Languages parsed for symbols (Phase 5: Python + Tree-sitter grammars).
CODE_LANGUAGES = {"python", "javascript", "typescript", "java", "go", "ruby", "rust", "c", "cpp"}


@dataclass
class ScannedFile:
    path: str  # repository-relative path, POSIX separators
    abs_path: str
    language: str
    size_bytes: int
    sha256: str
    is_python: bool
    is_entry_point: bool
    is_test: bool = False


def _sha256(file_path: str) -> str:
    h = hashlib.sha256()
    with open(file_path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def _should_ignore(abs_path: str, rel_path: str) -> bool:
    parts = rel_path.replace("\\", "/").split("/")
    for part in parts:
        if part in IGNORE_DIRS:
            return True
        # glob-ish match for *.egg-info etc.
        if any(part.startswith(prefix.rstrip("*")) for prefix in IGNORE_DIRS if prefix.endswith("*")):
            return True
    _, ext = os.path.splitext(rel_path)
    if ext.lower() in IGNORE_FILES:
        return True
    return False


def detect_language(abs_path: str, rel_path: str) -> str:
    _, ext = os.path.splitext(rel_path)
    return EXTENSION_LANGUAGE.get(ext.lower(), "text")


def is_entry_point(rel_path: str) -> bool:
    return os.path.basename(rel_path) in ENTRY_POINT_NAMES


def is_test_file(rel_path: str, language: str = "python") -> bool:
    """Test discovery for every supported language (Phase 5)."""
    norm = rel_path.replace("\\", "/")
    parts = norm.split("/")
    basename = parts[-1].lower()
    dirs = [p.lower() for p in parts[:-1]]

    if language == "python":
        if basename.startswith("test_") and basename.endswith(".py"):
            return True
        if basename.endswith("_test.py"):
            return True
        return any(part in ("tests", "test") for part in dirs)
    if language in ("javascript", "typescript"):
        if re.search(r"\.(test|spec)\.(js|jsx|ts|tsx|mjs|cjs)$", basename):
            return True
        return any(part in ("tests", "test", "__tests__") for part in dirs)
    if language == "java":
        return basename.endswith(("test.java", "tests.java")) or "test" in dirs
    if language == "go":
        return basename.endswith("_test.go")
    if language == "ruby":
        return basename.endswith("_spec.rb") or any(p in ("spec", "test", "tests") for p in dirs)
    if language == "rust":
        return any(p in ("tests", "test") for p in dirs)
    if language in ("c", "cpp"):
        return basename.startswith("test_") or basename.endswith(("_test.c", "_test.cpp"))
    return False


def scan_project(
    root_path: str,
    max_file_size_mb: int = 5,
    max_files: Optional[int] = None,
) -> list[ScannedFile]:
    """Walk `root_path` and return scanned Python + config files.

    The original directory tree is only read — never written to.

    ``max_files`` caps the total number of files scanned. When reached,
    scanning stops early to prevent resource exhaustion from
    attacker-controlled imports.
    """
    max_bytes = max_file_size_mb * 1024 * 1024
    scanned: list[ScannedFile] = []
    max_files = max_files if max_files is not None else settings.MAX_IMPORTED_FILES

    root_path = os.path.abspath(root_path)
    for dirpath, dirnames, filenames in os.walk(root_path, topdown=True):
        # Prune ignored directories in-place so os.walk does not descend.
        dirnames[:] = [
            d for d in dirnames if not _should_ignore(os.path.join(dirpath, d), d)
        ]
        for filename in filenames:
            if len(scanned) >= max_files:
                return scanned
            abs_path = os.path.join(dirpath, filename)
            rel_path = os.path.relpath(abs_path, root_path).replace("\\", "/")
            if _should_ignore(abs_path, rel_path):
                continue
            try:
                size_bytes = os.path.getsize(abs_path)
            except OSError:
                continue
            if size_bytes > max_bytes:
                continue  # skip oversized files; record as skipped below if desired
            try:
                sha256 = _sha256(abs_path)
            except OSError:
                continue
            language = detect_language(abs_path, rel_path)
            scanned.append(
                ScannedFile(
                    path=rel_path,
                    abs_path=abs_path,
                    language=language,
                    size_bytes=size_bytes,
                    sha256=sha256,
                    is_python=language == "python",
                    is_entry_point=is_entry_point(rel_path),
                    is_test=is_test_file(rel_path, language),
                )
            )
    scanned.sort(key=lambda f: f.path)
    return scanned
