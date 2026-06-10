"""Authentication API routes."""

from datetime import datetime, timezone
from uuid import UUID

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from src.config import get_settings
from src.core.security import (
    create_access_token,
    generate_api_key,
    create_refresh_token,
    decode_token,
    get_current_user,
    hash_password,
    verify_password,
)
from src.database import get_db
from src.models.tenant import ApiKey, Tenant, User
from src.schemas.common import ApiResponse
from src.schemas.tenant import (
    ApiKeyCreate,
    ApiKeyCreateResponse,
    ApiKeyResponse,
    RefreshRequest,
    RegisterRequest,
    TokenResponse,
    UserLogin,
    UserResponse,
)
from src.utils.exceptions import BadRequestError, UnauthorizedError

router = APIRouter(tags=["Authentication"])
settings = get_settings()


@router.post("/register", response_model=ApiResponse[TokenResponse])
async def register(body: RegisterRequest, db: AsyncSession = Depends(get_db)):
    """Register a new tenant with an admin user."""
    # Check email uniqueness
    result = await db.execute(select(User).where(User.email == body.email))
    if result.scalar_one_or_none():
        raise BadRequestError("Email already registered")

    # Create tenant
    tenant = Tenant(
        name=body.tenant_name,
        plan="free",
        quota=settings.default_tenant_quota,
        tokens_quota=settings.default_tenant_tokens_quota,
    )
    db.add(tenant)
    await db.flush()

    # Create admin user
    user = User(
        tenant_id=tenant.id,
        email=body.email,
        password_hash=hash_password(body.password),
        name=body.name,
        role="admin",
    )
    db.add(user)
    await db.flush()

    # Generate tokens
    access_token = create_access_token(user.id, tenant.id, user.role)
    refresh_token = create_refresh_token(user.id, tenant.id)

    return ApiResponse(
        data=TokenResponse(
            access_token=access_token,
            refresh_token=refresh_token,
            expires_in=settings.access_token_expire_minutes * 60,
            user=UserResponse.model_validate(user),
        ),
        message="Registration successful",
    )


@router.post("/login", response_model=ApiResponse[TokenResponse])
async def login(body: UserLogin, db: AsyncSession = Depends(get_db)):
    """Login with email and password."""
    result = await db.execute(select(User).where(User.email == body.email))
    user = result.scalar_one_or_none()

    if not user or not verify_password(body.password, user.password_hash):
        raise UnauthorizedError("Invalid email or password")
    if user.status != "active":
        raise UnauthorizedError("Account is disabled")

    # Update last login
    user.last_login_at = datetime.now(timezone.utc)
    await db.flush()

    access_token = create_access_token(user.id, user.tenant_id, user.role)
    refresh_token = create_refresh_token(user.id, user.tenant_id)

    return ApiResponse(
        data=TokenResponse(
            access_token=access_token,
            refresh_token=refresh_token,
            expires_in=settings.access_token_expire_minutes * 60,
            user=UserResponse.model_validate(user),
        ),
        message="Login successful",
    )


@router.post("/refresh", response_model=ApiResponse[TokenResponse])
async def refresh_token(body: RefreshRequest, db: AsyncSession = Depends(get_db)):
    """Refresh an access token.

    Validates the refresh token, checks the user is still active, and
    performs token rotation by issuing a brand-new refresh token.
    """
    payload = decode_token(body.refresh_token)
    if payload.get("type") != "refresh":
        raise UnauthorizedError("Invalid token type")

    user_id = payload.get("sub")
    if not user_id:
        raise UnauthorizedError("Invalid token payload")

    # Ensure user_id is a proper UUID object (JWT stores it as string)
    from uuid import UUID as PyUUID
    try:
        user_id = PyUUID(str(user_id))
    except (ValueError, AttributeError):
        raise UnauthorizedError("Invalid user ID in token")

    # Verify user still exists and is active
    result = await db.execute(select(User).where(User.id == user_id))
    user = result.scalar_one_or_none()
    if not user or user.status != "active":
        raise UnauthorizedError("User not found or inactive")

    # Verify tenant is still active
    tenant_result = await db.execute(select(Tenant).where(Tenant.id == user.tenant_id))
    tenant = tenant_result.scalar_one_or_none()
    if not tenant or tenant.status != "active":
        raise UnauthorizedError("Tenant suspended or not found")

    # Token rotation: issue new access + refresh tokens
    access_token = create_access_token(user.id, user.tenant_id, user.role)
    new_refresh = create_refresh_token(user.id, user.tenant_id)

    return ApiResponse(
        data=TokenResponse(
            access_token=access_token,
            refresh_token=new_refresh,
            expires_in=settings.access_token_expire_minutes * 60,
            user=UserResponse.model_validate(user),
        ),
    )


@router.post("/api-keys", response_model=ApiResponse[ApiKeyCreateResponse])
async def create_apikey(
    body: ApiKeyCreate,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Create a new API key for the current tenant."""
    raw_key, key_hash, key_prefix = generate_api_key()

    api_key = ApiKey(
        tenant_id=user.tenant_id,
        name=body.name,
        key_hash=key_hash,
        key_prefix=key_prefix,
        permissions=body.permissions,
        rate_limit=body.rate_limit,
        expires_at=body.expires_at,
    )
    db.add(api_key)
    await db.flush()

    resp = ApiKeyCreateResponse(
        id=api_key.id,
        name=api_key.name,
        key=raw_key,  # Only shown once
        key_prefix=key_prefix,
        permissions=api_key.permissions,
        rate_limit=api_key.rate_limit,
        expires_at=api_key.expires_at,
        status=api_key.status,
        created_at=api_key.created_at,
    )

    return ApiResponse(data=resp, message="Save the API key now — it won't be shown again")
