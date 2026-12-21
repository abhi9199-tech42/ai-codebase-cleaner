"""Shared per-file analysis: parse source and persist symbols.

Used by both the import pipeline (Phase 1) and incremental re-analysis
(Phase 5). Parsing is delegated to `app.services.parser`, which dispatches
Python to the stdlib AST and every other supported language to Tree-sitter.

A small in-process cache keyed by (language, sha256, basename) avoids
re-parsing identical files when the same content appears in multiple
projects/imports.
"""

from __future__ import annotations

import os
from collections import OrderedDict

from sqlalchemy.orm import Session

from app.models.file import File
from app.models.symbol import Symbol
from app.services.parser import ParseResult, parse_source

# Languages that produce symbols.
from app.services.scanner import CODE_LANGUAGES

_PARSE_CACHE_MAX = 2048
_PARSE_CACHE: "OrderedDict[tuple[str, str, str], ParseResult]" = OrderedDict()


def parse_cached(source: str, rel_path: str, language: str, sha256: str | None) -> ParseResult:
    """Parse `source`, reusing a cached result for identical content."""
    key = (language, sha256 or "", os.path.basename(rel_path))
    cached = _PARSE_CACHE.get(key)
    if cached is not None:
        _PARSE_CACHE.move_to_end(key)
        return cached
    result = parse_source(source, rel_path, language)
    _PARSE_CACHE[key] = result
    if len(_PARSE_CACHE) > _PARSE_CACHE_MAX:
        _PARSE_CACHE.popitem(last=False)
    return result


def read_source(abs_path: str) -> str:
    try:
        with open(abs_path, "r", encoding="utf-8", errors="replace") as handle:
            return handle.read()
    except OSError:
        return ""


def parse_and_store_file(
    db: Session,
    orm_file: File,
    abs_path: str,
    language: str,
    symbol_budget: int,
) -> tuple[list[Symbol], list[str], int]:
    """Parse one file and persist its symbols.

    Returns (persisted_symbols, imports, symbols_used). `symbol_budget` is the
    number of symbol slots remaining for the project (0 means stop parsing
    symbols but still record the file).
    """
    if language not in CODE_LANGUAGES or symbol_budget <= 0:
        orm_file.parsed = False
        return [], [], 0

    source = read_source(abs_path)
    result = parse_cached(source, orm_file.path, language, orm_file.sha256)

    orm_file.parsed = result.parsed
    orm_file.parse_error = result.parse_error
    orm_file.framework_hints = (
        [f"parse_error:{result.parse_error}"] if result.parse_error else []
    )

    orm_symbols: list[Symbol] = []
    for sym in result.symbols:
        if len(orm_symbols) >= symbol_budget:
            break
        orm_sym = Symbol(
            file_id=orm_file.id,
            symbol_type=sym.symbol_type,
            name=sym.name,
            qualified_name=sym.qualified_name,
            line_start=sym.line_start,
            line_end=sym.line_end,
            docstring=sym.docstring,
            cyclomatic_complexity=sym.cyclomatic_complexity,
            is_async=sym.is_async,
            is_api_endpoint=sym.is_api_endpoint,
            http_method=sym.http_method,
            route_path=sym.route_path,
            decorators=sym.decorators,
            returns_annotation=sym.returns_annotation,
        )
        db.add(orm_sym)
        orm_symbols.append(orm_sym)

    if orm_symbols:
        db.flush()
    return orm_symbols, result.imports, len(orm_symbols)
