"""Python source parser — AST (primary) + optional Tree-sitter.

PRD Phase 1: function and class discovery via Python AST + Tree-sitter,
with ≥99% parsing success on supported syntax. Detects API route decorators
(FastAPI @app.get, Flask @app.route, Django urlpatterns) and computes
cyclomatic complexity (radon) where available.
"""

from __future__ import annotations

import ast
import os
import re
from dataclasses import dataclass, field
from typing import Optional

# ---------------------------------------------------------------------------
# Optional Tree-sitter (graceful fallback to pure AST when unavailable).
#
# Phase 5: additional language support. `tree-sitter-language-pack` ships
# prebuilt grammars for JS/TS/Java/Go/Ruby/Rust/C/C++ (and many more).
# ---------------------------------------------------------------------------
try:  # pragma: no cover - depends on optional native package
    import tree_sitter
    from tree_sitter_language_pack import get_language as _ts_get_language

    _TREE_SITTER_AVAILABLE = True
except Exception:  # pragma: no cover
    _TREE_SITTER_AVAILABLE = False
    _ts_get_language = None

# ---------------------------------------------------------------------------
# Optional radon for cyclomatic complexity.
# ---------------------------------------------------------------------------
try:  # pragma: no cover - depends on optional package
    from radon.complexity import cc_visit

    _RADON_AVAILABLE = True
except Exception:  # pragma: no cover
    _RADON_AVAILABLE = False

FASTAPI_METHODS = {"get", "post", "put", "delete", "patch", "options", "head"}
FLASK_ROUTE_DECORATORS = {"route"}
DJANGO_URL_FUNCS = {"path", "re_path", "url"}


@dataclass
class SymbolInfo:
    symbol_type: str  # function | class | method | api_endpoint
    name: str
    qualified_name: str
    line_start: int
    line_end: int
    docstring: Optional[str] = None
    cyclomatic_complexity: Optional[int] = None
    is_async: bool = False
    is_api_endpoint: bool = False
    http_method: Optional[str] = None
    route_path: Optional[str] = None
    decorators: list[str] = field(default_factory=list)
    returns_annotation: Optional[str] = None


@dataclass
class ParseResult:
    file_path: str
    language: str
    parsed: bool
    parse_error: Optional[str] = None
    symbols: list[SymbolInfo] = field(default_factory=list)
    api_endpoints: list[SymbolInfo] = field(default_factory=list)
    imports: list[str] = field(default_factory=list)
    complexity_total: Optional[int] = None


def _annotation_to_str(node: Optional[ast.AST]) -> Optional[str]:
    if node is None:
        return None
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        return f"{_annotation_to_str(node.value)}.{node.attr}"
    if isinstance(node, ast.Subscript):
        return f"{_annotation_to_str(node.value)}[...]"
    return "annotation"


def _decorator_names(node: ast.AST) -> list[str]:
    names: list[str] = []
    for dec in getattr(node, "decorator_list", []) or []:
        if isinstance(dec, ast.Name):
            names.append(dec.id)
        elif isinstance(dec, ast.Attribute):
            names.append(_attr_chain(dec))
        elif isinstance(dec, ast.Call):
            if isinstance(dec.func, ast.Name):
                names.append(dec.func.id)
            elif isinstance(dec.func, ast.Attribute):
                names.append(_attr_chain(dec.func))
    return names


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


def _extract_route_path(dec: ast.Call) -> Optional[str]:
    for arg in dec.args:
        if isinstance(arg, ast.Constant) and isinstance(arg.value, str):
            return arg.value
    for kw in dec.keywords:
        if kw.arg == "path" and isinstance(kw.value, ast.Constant) and isinstance(kw.value.value, str):
            return kw.value.value
    return None


def _classify_endpoint(decorators: list[str]):
    for dec in decorators:
        if "." in dec:
            prefix, _, method = dec.rpartition(".")
            if prefix.lower() in ("app", "router", "api") and method.lower() in FASTAPI_METHODS:
                return method.upper(), None

    # Flask / blueprint route decorators: @app.route, @bp.route, @app.get, ...
    for dec in decorators:
        suffix = dec.rpartition(".")[2].lower() if "." in dec else dec.lower()
        if suffix in FLASK_ROUTE_DECORATORS:
            return "GET", None
        if "." in dec and suffix in FASTAPI_METHODS:
            return suffix.upper(), None
    return None, None


def _flask_route_method(node: ast.AST) -> Optional[str]:
    """Resolve Flask methods=[...] keyword on an @app.route decorator call."""
    if not isinstance(node, ast.Call):
        return None
    for kw in node.keywords:
        if kw.arg == "methods" and isinstance(kw.value, (ast.List, ast.Tuple)):
            methods = [
                elt.value.upper()
                for elt in kw.value.elts
                if isinstance(elt, ast.Constant) and isinstance(elt.value, str)
            ]
            if len(methods) == 1:
                return methods[0]
            if methods:
                return "ROUTE"
    return None


def _django_urlpatterns(tree: ast.AST) -> list[SymbolInfo]:
    """Discover Django URL patterns (`urlpatterns = [path(...), ...]`)."""
    found: list[SymbolInfo] = []
    for node in ast.walk(tree):
        targets: list[ast.AST] = []
        if isinstance(node, ast.Assign):
            targets = list(node.targets)
            value = node.value
        elif isinstance(node, ast.AnnAssign):
            targets = [node.target]
            value = node.value
        else:
            continue
        if value is None or not any(
            isinstance(t, ast.Name) and t.id == "urlpatterns" for t in targets
        ):
            continue
        if not isinstance(value, (ast.List, ast.Tuple)):
            continue
        for elt in value.elts:
            if not isinstance(elt, ast.Call):
                continue
            func = elt.func
            func_name = _attr_chain(func) if isinstance(func, ast.Attribute) else getattr(func, "id", "")
            if func_name.rpartition(".")[2] not in DJANGO_URL_FUNCS:
                continue
            route_path = None
            if elt.args and isinstance(elt.args[0], ast.Constant) and isinstance(elt.args[0].value, str):
                route_path = elt.args[0].value
            view_name = "view"
            if len(elt.args) > 1:
                view = elt.args[1]
                if isinstance(view, ast.Attribute):
                    view_name = _attr_chain(view)
                elif isinstance(view, ast.Name):
                    view_name = view.id
            found.append(
                SymbolInfo(
                    symbol_type="api_endpoint",
                    name=f"{view_name} [{route_path or ''}]",
                    qualified_name=f"urls.{view_name}",
                    line_start=elt.lineno,
                    line_end=getattr(elt, "end_lineno", elt.lineno),
                    is_api_endpoint=True,
                    http_method=None,
                    route_path=route_path,
                    cyclomatic_complexity=1,
                    decorators=["django.urls"],
                )
            )
    return found


def _node_complexity(node: ast.AST) -> int:
    """Cyclomatic complexity from the stdlib AST (radon-free fallback).

    Counts decision points: if/for/while/except/assert/if-exp, boolean
    operators, comprehension filters, and match cases. Base complexity = 1.
    """
    score = 1
    for child in ast.walk(node):
        if child is node:
            continue
        if isinstance(
            child,
            (
                ast.If,
                ast.For,
                ast.AsyncFor,
                ast.While,
                ast.ExceptHandler,
                ast.IfExp,
                ast.Assert,
            ),
        ):
            score += 1
        elif isinstance(child, ast.BoolOp):
            score += max(0, len(child.values) - 1)
        elif isinstance(child, ast.comprehension):
            score += len(child.ifs)
        elif hasattr(ast, "match_case") and isinstance(child, ast.match_case):
            score += 1
    return score


def _complexity(source: str) -> Optional[int]:
    if _RADON_AVAILABLE:
        try:
            total = 0
            for block in cc_visit(source):
                total += block.complexity
            return total or None
        except Exception:
            return None
    try:
        tree = ast.parse(source)
        funcs = [
            n
            for n in ast.walk(tree)
            if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))
        ]
        if not funcs:
            return None
        return sum(_node_complexity(fn) for fn in funcs)
    except Exception:
        return None


def parse_python(source: str, file_path: str = "<unknown>") -> ParseResult:
    """Parse a single Python source file.

    Uses Python's `ast` module as the authoritative parser (≥99% success on
    supported syntax). Tree-sitter is available as a corroborating pass when
    installed. Never raises — parse errors are captured in `parse_error`.
    """
    result = ParseResult(file_path=file_path, language="python", parsed=False)

    try:
        tree = ast.parse(source, filename=file_path)
    except SyntaxError as exc:
        result.parse_error = f"SyntaxError: {exc}"
        return result
    except Exception as exc:  # pragma: no cover - defensive
        result.parse_error = f"ParseError: {exc}"
        return result

    result.parsed = True
    result.complexity_total = _complexity(source)

    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                result.imports.append(alias.name)
        elif isinstance(node, ast.ImportFrom):
            if node.module:
                result.imports.append(node.module)

    class _Visitor(ast.NodeVisitor):
        def __init__(self, outer):
            self.outer = outer
            self._class_stack: list[str] = []

        def _qname(self, name: str) -> str:
            return ".".join(self._class_stack + [name]) if self._class_stack else name

        def visit_ClassDef(self, node: ast.ClassDef) -> None:
            qname = self._qname(node.name)
            self.outer.symbols.append(
                SymbolInfo(
                    symbol_type="class",
                    name=node.name,
                    qualified_name=qname,
                    line_start=node.lineno,
                    line_end=getattr(node, "end_lineno", node.lineno),
                    docstring=ast.get_docstring(node),
                    decorators=_decorator_names(node),
                )
            )
            self._class_stack.append(node.name)
            self.generic_visit(node)
            self._class_stack.pop()

        def visit_FunctionDef(self, node: ast.FunctionDef) -> None:
            self._add_function(node, is_async=False)

        def visit_AsyncFunctionDef(self, node: ast.AsyncFunctionDef) -> None:
            self._add_function(node, is_async=True)

        def _add_function(self, node, is_async: bool) -> None:
            in_class = bool(self._class_stack)
            symbol_type = "method" if in_class else "function"
            qname = self._qname(node.name)

            decorators = _decorator_names(node)
            http_method, _route_hint = _classify_endpoint(decorators)
            is_endpoint = http_method is not None
            if is_endpoint:
                symbol_type = "api_endpoint"

            # Flask @app.route(..., methods=[...]) carries its own HTTP method.
            if is_endpoint and any(
                d.rpartition(".")[2].lower() == "route" for d in decorators
            ):
                for dec_node in getattr(node, "decorator_list", []) or []:
                    if not isinstance(dec_node, ast.Call):
                        continue
                    func_name = (
                        _attr_chain(dec_node.func)
                        if isinstance(dec_node.func, ast.Attribute)
                        else getattr(dec_node.func, "id", "")
                    )
                    if func_name.rpartition(".")[2].lower() == "route":
                        route_method = _flask_route_method(dec_node)
                        if route_method:
                            http_method = route_method
                        break

            route_path = None
            for dec in getattr(node, "decorator_list", []) or []:
                if isinstance(dec, ast.Call):
                    candidate = _extract_route_path(dec)
                    if candidate:
                        route_path = candidate
                        break

            self.outer.symbols.append(
                SymbolInfo(
                    symbol_type=symbol_type,
                    name=node.name,
                    qualified_name=qname,
                    line_start=node.lineno,
                    line_end=getattr(node, "end_lineno", node.lineno),
                    docstring=ast.get_docstring(node),
                    is_async=is_async,
                    is_api_endpoint=is_endpoint,
                    http_method=http_method,
                    route_path=route_path,
                    cyclomatic_complexity=_node_complexity(node),
                    decorators=decorators,
                    returns_annotation=_annotation_to_str(node.returns),
                )
            )
            self.generic_visit(node)

    visitor = _Visitor(result)
    visitor.visit(tree)

    if os.path.basename(file_path.replace("\\", "/")) == "urls.py":
        result.symbols.extend(_django_urlpatterns(tree))

    if _RADON_AVAILABLE:
        try:
            from radon.complexity import cc_visit

            complexity_map: dict[int, int] = {}
            for block in cc_visit(source):
                complexity_map[block.lineno] = block.complexity
            for sym in result.symbols:
                if sym.line_start in complexity_map:
                    sym.cyclomatic_complexity = complexity_map[sym.line_start]
        except Exception:
            pass

    result.api_endpoints = [s for s in result.symbols if s.is_api_endpoint]
    return result


# ===========================================================================
# Phase 5 — additional language support (Tree-sitter)
#
# Python keeps its authoritative stdlib-AST parser above. Every other
# supported language is parsed with Tree-sitter grammars, producing the same
# `ParseResult` shape so the rest of the pipeline (graph, scoring, detection,
# sandbox validation) works unchanged.
# ===========================================================================

# Languages the scanner may hand to `parse_source()`.
SUPPORTED_LANGUAGES = {
    "python",
    "javascript",
    "typescript",
    "java",
    "go",
    "ruby",
    "rust",
    "c",
    "cpp",
}

# Scanner language -> Tree-sitter grammar name. `.tsx` needs the TSX grammar.
_TS_GRAMMAR = {
    "javascript": "javascript",
    "typescript": "typescript",
    "java": "java",
    "go": "go",
    "ruby": "ruby",
    "rust": "rust",
    "c": "c",
    "cpp": "cpp",
}

_TS_PARSERS: dict[str, object] = {}

# node type -> (symbol_type | None, name field | None, is_container)
_TS_SYMBOL_NODES: dict[str, dict[str, tuple[Optional[str], Optional[str], bool]]] = {
    "javascript": {
        "function_declaration": ("function", "name", False),
        "generator_function_declaration": ("function", "name", False),
        "class_declaration": ("class", "name", True),
        "method_definition": ("method", "name", False),
    },
    "typescript": {
        "function_declaration": ("function", "name", False),
        "generator_function_declaration": ("function", "name", False),
        "class_declaration": ("class", "name", True),
        "abstract_class_declaration": ("class", "name", True),
        "method_definition": ("method", "name", False),
        "interface_declaration": ("class", "name", True),
        "enum_declaration": ("class", "name", True),
        "type_alias_declaration": ("class", "name", False),
    },
    "java": {
        "class_declaration": ("class", "name", True),
        "interface_declaration": ("class", "name", True),
        "enum_declaration": ("class", "name", True),
        "record_declaration": ("class", "name", True),
        "method_declaration": ("method", "name", False),
        "constructor_declaration": ("method", "name", False),
    },
    "go": {
        "function_declaration": ("function", "name", False),
        "method_declaration": ("method", "name", False),
    },
    "ruby": {
        "class": ("class", "name", True),
        "module": ("class", "name", True),
        "method": ("function", "name", False),
        "singleton_method": ("method", "name", False),
    },
    "rust": {
        "function_item": ("function", "name", False),
        "struct_item": ("class", "name", True),
        "enum_item": ("class", "name", True),
        "trait_item": ("class", "name", True),
        "impl_item": (None, None, True),  # container: impl <Type>
    },
    "c": {
        "function_definition": ("function", None, False),
        "struct_specifier": ("class", "name", True),
    },
    "cpp": {
        "function_definition": ("function", None, False),
        "class_specifier": ("class", "name", True),
        "struct_specifier": ("class", "name", True),
        "namespace_definition": (None, "name", True),
    },
}

_TS_DECISION_TYPES = {
    "if_statement",
    "for_statement",
    "for_in_statement",
    "for_of_statement",
    "while_statement",
    "do_statement",
    "switch_case",
    "catch_clause",
    "ternary_expression",
    "elif_clause",
    "match_arm",
    "when",
    "case_clause",
    "guard_clause",
    "conditional_expression",
}


def tree_sitter_available() -> bool:
    """True when Tree-sitter grammars are installed (multi-language parsing)."""
    return _TREE_SITTER_AVAILABLE


def _ts_parser(grammar: str):
    parser = _TS_PARSERS.get(grammar)
    if parser is None:
        language = _ts_get_language(grammar)
        parser = tree_sitter.Parser(language)
        _TS_PARSERS[grammar] = parser
    return parser


def _text(node, source_bytes: bytes) -> str:
    return source_bytes[node.start_byte : node.end_byte].decode("utf-8", "replace")


def _field(node, source_bytes: bytes, name: str) -> Optional[str]:
    child = node.child_by_field_name(name)
    return _text(child, source_bytes) if child is not None else None


def _line_of(source_bytes: bytes, byte_offset: int) -> int:
    return source_bytes.count(b"\n", 0, byte_offset) + 1


def _walk_nodes(root, types: set[str]):
    """Yield every descendant node whose type is in `types` (iterative)."""
    stack = [root]
    while stack:
        node = stack.pop()
        if node.type in types:
            yield node
        stack.extend(node.children)


def _c_function_name(node, source_bytes: bytes) -> Optional[str]:
    """Extract the identifier from a C/C++ function_definition declarator."""
    declarators = list(_walk_nodes(node, {"function_declarator"}))
    if not declarators:
        return None
    decl = declarators[0]
    # Walk down `declarator` fields until an identifier is reached.
    cur = decl.child_by_field_name("declarator") or decl
    seen = 0
    while cur is not None and seen < 12:
        if cur.type in ("identifier", "field_identifier", "qualified_identifier"):
            return _text(cur, source_bytes)
        nxt = cur.child_by_field_name("declarator")
        if nxt is None:
            for child in cur.children:
                if child.type in ("identifier", "field_identifier", "qualified_identifier"):
                    return _text(child, source_bytes)
            break
        cur = nxt
        seen += 1
    return None


def _go_receiver_type(node, source_bytes: bytes) -> Optional[str]:
    receiver = node.child_by_field_name("receiver")
    if receiver is None:
        return None
    names = re.findall(r"[A-Za-z_]\w*", _text(receiver, source_bytes))
    # Drop the receiver variable name; keep the last type identifier.
    return names[-1] if names else None


def _ts_complexity(node, source_bytes: bytes) -> int:
    score = 1
    stack = [node]
    while stack:
        cur = stack.pop()
        if cur is not node:
            if cur.type in _TS_DECISION_TYPES:
                score += 1
            elif cur.type == "binary_expression":
                op = cur.child_by_field_name("operator")
                if op is not None and _text(op, source_bytes) in ("&&", "||", "and", "or"):
                    score += 1
        stack.extend(cur.children)
    return score


def _ts_symbol_walk(node, source_bytes: bytes, language: str, result: ParseResult, class_stack: list[str]) -> None:
    mapping = _TS_SYMBOL_NODES.get(language, {})
    entry = mapping.get(node.type)
    pushed = False

    if entry is not None:
        symbol_type, name_field, is_container = entry
        if node.type in ("function_definition", "method_declaration") and language in ("c", "cpp"):
            name = _c_function_name(node, source_bytes)
        elif name_field:
            name = _field(node, source_bytes, name_field)
        else:
            name = None

        # Rust `impl Type { ... }` has no name field — use the type as container.
        if node.type == "impl_item" and language == "rust":
            type_node = node.child_by_field_name("type")
            name = _text(type_node, source_bytes) if type_node is not None else None

        if name:
            qname = ".".join(class_stack + [name]) if class_stack else name
            if symbol_type:
                if language in ("ruby", "rust") and class_stack and symbol_type == "function":
                    symbol_type = "method"
                if node.type == "method_declaration" and language == "go":
                    receiver = _go_receiver_type(node, source_bytes)
                    if receiver:
                        qname = ".".join(class_stack + [receiver, name])
                if node.type == "method_declaration" and language == "java":
                    symbol_type = "method"
                result.symbols.append(
                    SymbolInfo(
                        symbol_type=symbol_type,
                        name=name,
                        qualified_name=qname,
                        line_start=node.start_point[0] + 1,
                        line_end=node.end_point[0] + 1,
                        cyclomatic_complexity=_ts_complexity(node, source_bytes),
                        is_async=False,
                    )
                )
            if is_container:
                class_stack.append(name)
                pushed = True

    # JS/TS: `const fn = () => {}` / `const fn = function () {}`
    if language in ("javascript", "typescript") and node.type == "variable_declarator":
        value = node.child_by_field_name("value")
        if value is not None and value.type in ("arrow_function", "function_expression", "function"):
            name = _field(node, source_bytes, "name")
            if name:
                qname = ".".join(class_stack + [name]) if class_stack else name
                result.symbols.append(
                    SymbolInfo(
                        symbol_type="function",
                        name=name,
                        qualified_name=qname,
                        line_start=node.start_point[0] + 1,
                        line_end=node.end_point[0] + 1,
                        cyclomatic_complexity=_ts_complexity(value, source_bytes),
                    )
                )

    for child in node.children:
        _ts_symbol_walk(child, source_bytes, language, result, class_stack)

    if pushed:
        class_stack.pop()


def _ts_imports(root, source_bytes: bytes, language: str, result: ParseResult) -> None:
    if language in ("javascript", "typescript"):
        for node in _walk_nodes(root, {"import_statement"}):
            source = node.child_by_field_name("source")
            if source is not None:
                result.imports.append(_text(source, source_bytes).strip("'\"`"))
        for node in _walk_nodes(root, {"call_expression"}):
            fn = node.child_by_field_name("function")
            if fn is None or _text(fn, source_bytes) not in ("require", "import"):
                continue
            args = node.child_by_field_name("arguments")
            if args is not None and args.named_children:
                candidate = _text(args.named_children[0], source_bytes).strip("'\"`")
                if candidate:
                    result.imports.append(candidate)
    elif language == "java":
        for node in _walk_nodes(root, {"import_declaration"}):
            text = _text(node, source_bytes).strip()
            text = re.sub(r"^import\s+(static\s+)?", "", text).rstrip(";").strip()
            if text:
                result.imports.append(text)
    elif language == "go":
        for node in _walk_nodes(root, {"import_spec"}):
            path = node.child_by_field_name("path")
            text = _text(path, source_bytes) if path is not None else _text(node, source_bytes)
            text = text.strip().strip('"`')
            if text:
                result.imports.append(text)
    elif language == "ruby":
        for node in _walk_nodes(root, {"call", "call_expression"}):
            method = node.child_by_field_name("method") or node.child_by_field_name("function")
            if method is None or _text(method, source_bytes) not in ("require", "require_relative", "load"):
                continue
            for child in node.children:
                if child.type in ("string", "string_literal", "argument_list"):
                    candidate = _text(child, source_bytes).strip("'\"()")
                    if candidate:
                        result.imports.append(candidate)
    elif language == "rust":
        for node in _walk_nodes(root, {"use_declaration"}):
            text = _text(node, source_bytes).strip()
            text = re.sub(r"^use\s+", "", text).rstrip(";").strip()
            if text:
                result.imports.append(text)
    elif language in ("c", "cpp"):
        for node in _walk_nodes(root, {"preproc_include"}):
            path = node.child_by_field_name("path")
            text = _text(path, source_bytes) if path is not None else _text(node, source_bytes)
            text = re.sub(r"^#include\s*", "", text).strip().strip('<>"')
            if text:
                result.imports.append(text)


_TS_ENDPOINT_PATTERNS: dict[str, list[tuple[str, int]]] = {
    "javascript": [
        (r"\b(?:app|router|server|api)\.(get|post|put|patch|delete|options|head)\s*\(\s*['\"`]([^'\"`]+)['\"`]", 2),
    ],
    "typescript": [
        (r"\b(?:app|router|server|api)\.(get|post|put|patch|delete|options|head)\s*\(\s*['\"`]([^'\"`]+)['\"`]", 2),
    ],
    "java": [
        (r"@(Get|Post|Put|Delete|Patch|Request)Mapping\s*\(\s*(?:value\s*=\s*|path\s*=\s*)?[\"']([^\"']+)[\"']", 2),
    ],
    "go": [
        (r"\.(GET|POST|PUT|DELETE|PATCH)\s*\(\s*\"([^\"]+)\"", 2),
        (r"HandleFunc\s*\(\s*\"([^\"]+)\"", 1),
    ],
    "ruby": [
        (r"^\s*(get|post|put|patch|delete)\s+['\"]([^'\"]+)['\"]", 2),
    ],
    "rust": [
        (r"#\[(get|post|put|delete|patch)\(\s*\"([^\"]+)\"\s*\)\]", 2),
    ],
}


def _ts_endpoints(source: str, source_bytes: bytes, language: str, result: ParseResult) -> None:
    patterns = _TS_ENDPOINT_PATTERNS.get(language, [])
    seen: set[tuple[str, str, int]] = set()
    for pattern, path_group in patterns:
        for match in re.finditer(pattern, source, re.MULTILINE):
            if pattern.startswith(r"HandleFunc"):
                method, path = "GET", match.group(1)
            else:
                method = match.group(1).upper()
                if method == "REQUEST":
                    method = "ROUTE"
                path = match.group(path_group)
            line = _line_of(source_bytes, match.start())
            key = (method, path, line)
            if key in seen:
                continue
            seen.add(key)
            result.symbols.append(
                SymbolInfo(
                    symbol_type="api_endpoint",
                    name=f"{method} {path}",
                    qualified_name=f"{method} {path}",
                    line_start=line,
                    line_end=line,
                    is_api_endpoint=True,
                    http_method=method,
                    route_path=path,
                    cyclomatic_complexity=1,
                )
            )


def parse_tree_sitter(source: str, file_path: str = "<unknown>", language: str = "javascript") -> ParseResult:
    """Parse a non-Python source file with Tree-sitter.

    Never raises — parse failures are captured in `parse_error` and partial
    symbols are still returned when the grammar recovers.
    """
    result = ParseResult(file_path=file_path, language=language, parsed=False)
    if not _TREE_SITTER_AVAILABLE:
        result.parse_error = "Tree-sitter is not installed"
        return result

    grammar = _TS_GRAMMAR.get(language, language)
    if grammar == "typescript" and file_path.lower().endswith(".tsx"):
        grammar = "tsx"

    try:
        parser = _ts_parser(grammar)
        source_bytes = source.encode("utf-8", "replace")
        tree = parser.parse(source_bytes)
    except Exception as exc:  # pragma: no cover - defensive
        result.parse_error = f"TreeSitterError: {exc}"
        return result

    root = tree.root_node
    if root.has_error:
        result.parse_error = "TreeSitterError: syntax errors in file"
    result.parsed = not root.has_error

    _ts_symbol_walk(root, source_bytes, language, result, [])
    _ts_imports(root, source_bytes, language, result)
    _ts_endpoints(source, source_bytes, language, result)

    complexities = [
        s.cyclomatic_complexity for s in result.symbols if s.cyclomatic_complexity is not None
    ]
    result.complexity_total = sum(complexities) if complexities else None
    result.api_endpoints = [s for s in result.symbols if s.is_api_endpoint]
    return result


def parse_source(source: str, file_path: str = "<unknown>", language: str = "python") -> ParseResult:
    """Language-dispatching parser used by the import and incremental pipelines."""
    if language == "python":
        return parse_python(source, file_path)
    if language in SUPPORTED_LANGUAGES and _TREE_SITTER_AVAILABLE:
        return parse_tree_sitter(source, file_path, language)
    return ParseResult(
        file_path=file_path,
        language=language,
        parsed=False,
        parse_error=f"unsupported language: {language}",
    )

