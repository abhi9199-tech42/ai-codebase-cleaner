"""Shared schema primitives."""

from pydantic import BaseModel, ConfigDict


class BaseSchema(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class Message(BaseSchema):
    message: str


class Pagination(BaseSchema):
    page: int = 1
    page_size: int = 50
