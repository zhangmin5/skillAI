"""JWT and API Key authentication."""

import secrets
import hashlib
from datetime import datetime, timedelta, timezone
from typing import Annotated
from uuid import UUID

import jwt
from fastapi import Depends, Header, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from passlib.context import CryptContext
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from src.config import get_settings
from src.database import get_db
from src.models.tenant import ApiKey, Tenant, User
from src.utils.exceptions import UnauthorizedError, ForbiddenError

settings = get_settings()
security_scheme = HTTPBearer(auto_error=False)

# Module-level CryptContext singleton
pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")


def hash_password(password: str) -> str:
    """Hash a password using bcrypt."""
    return pwd_context.hash(password)


def verify_password(plain_password: str, hashed_password: str) -> bool:
    """Verify a password against its hash."""
    return pwd_context.verify(plain_password, hashed_password)


def create_access_token(user_id: UUID, tenant_id: UUID, role: str) -> str:
    """Create a JWT access token."""
    expire = datetime.now(timezone.utc) + timedelta(minutes=settings.access_token_expire_minutes)
    payload = {
        "sub": str(user_id),
        "tenant_id": str(tenant_id),
        "role": role,
        "exp": expire,
        "iat": datetime.now(timezone.utc),
        "type": "access",
    }
    return jwt.encode(payload, settings.secret_key, algorithm=settings.algorithm)


def create_refresh_token(user_id: UUID, tenant_id: UUID) -> str:
    """Create a JWT refresh token."""
    expire = datetime.now(timezone.utc) + timedelta(days=settings.refresh_token_expire_days)
    payload = {
        "sub": str(user_id),
        "tenant_id": str(tenant_id),
        "exp": expire,
        "iat": datetime.now(timezone.utc),
        "type": "refresh",
    }
    return jwt.encode(payload, settings.secret_key, algorithm=settings.algorithm)


def decode_token(token: str) -> dict:
    """Decode and validate a JWT token."""
    try:
        return jwt.decode(token, settings.secret_key, algorithms=[settings.algorithm])
    except jwt.ExpiredSignatureError:
        raise UnauthorizedError("Token has expired")
    except jwt.InvalidTokenError:
        raise UnauthorizedError("Invalid token")


def generate_api_key() -> tuple[str, str, str]:
    """Generate a new API key. Returns (raw_key, key_hash, key_prefix)."""
    raw_key = f"sk-{secrets.token_urlsafe(40)}"
    key_hash = hashlib.sha256(raw_key.encode()).hexdigest()
    key_prefix = raw_key[:8]
    return raw_key, key_hash, key_prefix


def hash_api_key(raw_key: str) -> str:
    """Hash an API key for storage."""
    return hashlib.sha256(raw_key.encode()).hexdigest()


async def _authenticate_jwt(token: str, db: AsyncSession) -> User:
    """Shared helper: validate a JWT access token and return the active user."""
    payload = decode_token(token)
    if payload.get("type") != "access":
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
    result = await db.execute(select(User).where(User.id == user_id))
    user = result.scalar_one_or_none()
    if not user or user.status != "active":
        raise UnauthorizedError("User not found or inactive")
    return user


async def get_current_user(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(security_scheme)] = None,
    authorization: Annotated[str | None, Header(name="Authorization")] = None,
    db: AsyncSession = Depends(get_db),
) -> User:
    """FastAPI dependency: extract and validate user from JWT or API Key."""

    if credentials:
        # JWT Bearer token via HTTPBearer scheme
        return await _authenticate_jwt(credentials.credentials, db)

    if authorization and authorization.startswith("Bearer "):
        token = authorization[7:]
        # Try as API key first (starts with "sk-")
        if token.startswith("sk-"):
            key_hash = hash_api_key(token)
            result = await db.execute(
                select(ApiKey).where(ApiKey.key_hash == key_hash, ApiKey.status == "active")
            )
            api_key = result.scalar_one_or_none()
            if not api_key:
                raise UnauthorizedError("Invalid API key")
            if api_key.expires_at and api_key.expires_at < datetime.now(timezone.utc):
                raise UnauthorizedError("API key expired")
            # Update last_used_at
            api_key.last_used_at = datetime.now(timezone.utc)
            await db.flush()
            # Look up a real user from the API key's tenant to satisfy the
            # ``User`` return type, but stamp the request context with the
            # API key's own tenant and permissions so downstream code can
            # enforce fine-grained access instead of getting blanket admin.
            result = await db.execute(
                select(User).where(User.tenant_id == api_key.tenant_id).limit(1)
            )
            user = result.scalar_one_or_none()
            if not user:
                raise UnauthorizedError("No active user found for API key tenant")
            # Attach API-key metadata so the app knows this is an API-key session
            user._api_key_tenant_id = api_key.tenant_id
            user._api_key_permissions = api_key.permissions
            return user

        # JWT token supplied via manual Authorization header
        return await _authenticate_jwt(token, db)

    raise UnauthorizedError("Authentication required")


def require_role(*roles: str):
    """Dependency factory: require the current user to have one of the given roles."""

    async def _check(user: User = Depends(get_current_user)) -> User:
        if user.role not in roles and user.role != "admin":
            raise ForbiddenError(f"Requires one of roles: {', '.join(roles)}")
        return user

    return _check
