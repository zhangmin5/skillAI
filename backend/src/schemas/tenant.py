"""Tenant, User and API Key schemas."""

from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel, EmailStr, Field

from src.schemas.common import BaseSchema


# ── Tenant ────────────────────────────────────────────────────

class TenantCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=100)
    plan: str = Field(default="free", pattern="^(free|pro|enterprise)$")


class TenantUpdate(BaseModel):
    name: str | None = None
    plan: str | None = None
    settings: dict[str, Any] | None = None


class TenantResponse(BaseSchema):
    id: UUID
    name: str
    plan: str
    quota: int
    tokens_quota: int
    settings: dict[str, Any]
    status: str
    created_at: datetime


# ── User ──────────────────────────────────────────────────────

class UserCreate(BaseModel):
    email: EmailStr
    password: str = Field(..., min_length=8, max_length=128)
    name: str = Field(..., min_length=1, max_length=100)


class UserLogin(BaseModel):
    email: EmailStr
    password: str


class UserResponse(BaseSchema):
    id: UUID
    tenant_id: UUID
    email: str
    name: str
    avatar_url: str | None
    role: str
    status: str
    created_at: datetime


class UserUpdate(BaseModel):
    name: str | None = None
    avatar_url: str | None = None


# ── Auth ──────────────────────────────────────────────────────

class RegisterRequest(BaseModel):
    """Register a new tenant with an admin user."""

    tenant_name: str = Field(..., min_length=1, max_length=100)
    email: EmailStr
    password: str = Field(..., min_length=8, max_length=128)
    name: str = Field(..., min_length=1, max_length=100)


class TokenResponse(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    expires_in: int
    user: UserResponse


class RefreshRequest(BaseModel):
    refresh_token: str


# ── API Key ───────────────────────────────────────────────────

class ApiKeyCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=100)
    permissions: dict[str, list[str]] = Field(default_factory=dict)
    rate_limit: int = Field(default=60, ge=1, le=10000)
    expires_at: datetime | None = None


class ApiKeyResponse(BaseSchema):
    id: UUID
    name: str
    key_prefix: str
    permissions: dict[str, list[str]]
    rate_limit: int
    expires_at: datetime | None
    status: str
    created_at: datetime


class ApiKeyCreateResponse(ApiKeyResponse):
    """Response when creating an API key — includes the full key (only shown once)."""
    key: str
