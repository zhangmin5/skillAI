"""Common Pydantic schemas shared across modules."""

from datetime import datetime
from typing import Any, Generic, TypeVar
from uuid import UUID

from pydantic import BaseModel, ConfigDict


# ── Base schemas ──────────────────────────────────────────────

class BaseSchema(BaseModel):
    """Base schema with common config."""

    model_config = ConfigDict(from_attributes=True)


class IDSchema(BaseSchema):
    """Schema with an ID field."""

    id: UUID


class TimestampSchema(BaseSchema):
    """Schema with timestamp fields."""

    created_at: datetime
    updated_at: datetime | None = None


# ── Pagination ────────────────────────────────────────────────

class PaginationParams(BaseModel):
    """Pagination parameters."""

    page: int = 1
    page_size: int = 20

    @property
    def offset(self) -> int:
        return (self.page - 1) * self.page_size


class PaginatedResponse(BaseSchema, Generic[TypeVar("T")]):
    """Paginated response wrapper."""

    items: list[Any]
    total: int
    page: int
    page_size: int
    total_pages: int

    @classmethod
    def create(cls, items: list, total: int, page: int, page_size: int) -> "PaginatedResponse":
        import math
        return cls(
            items=items,
            total=total,
            page=page,
            page_size=page_size,
            total_pages=math.ceil(total / page_size) if page_size > 0 else 0,
        )


# ── API Response ──────────────────────────────────────────────

class ApiResponse(BaseSchema, Generic[TypeVar("T")]):
    """Standard API response wrapper."""

    success: bool = True
    data: Any = None
    message: str = ""
    error_code: str | None = None


class ErrorResponse(BaseSchema):
    """Error response."""

    success: bool = False
    detail: str
    error_code: str | None = None
