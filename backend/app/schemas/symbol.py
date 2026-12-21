"""Symbol schemas."""

from typing import Optional
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class SymbolOut(BaseModel):
    id: int
    symbol_type: str  # function | class | method | api_endpoint
    name: str
    qualified_name: Optional[str] = None
    line_start: int
    line_end: int
    docstring: Optional[str] = None
    cyclomatic_complexity: Optional[int] = None
    is_async: bool = False
    is_api_endpoint: bool = False
    http_method: Optional[str] = None
    route_path: Optional[str] = None
    decorators: list[str] = []
    returns_annotation: Optional[str] = None

    model_config = ConfigDict(from_attributes=True)


class SymbolListOut(BaseModel):
    symbols: list[SymbolOut]
    total: int
