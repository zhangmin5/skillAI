"""Multi-tenant middleware and dependency."""

from typing import Annotated
from uuid import UUID

from fastapi import Depends, Query, Request
from sqlalchemy.ext.asyncio import AsyncSession

from src.core.security import get_current_user
from src.database import get_db
from src.models.tenant import Tenant, User
from src.utils.exceptions import ForbiddenError, NotFoundError


async def get_current_tenant(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Tenant:
    """Get the current user's tenant, ensuring it's active."""
    from sqlalchemy import select
    result = await db.execute(select(Tenant).where(Tenant.id == user.tenant_id))
    tenant = result.scalar_one_or_none()
    if not tenant:
        raise NotFoundError("Tenant", str(user.tenant_id))
    if tenant.status != "active":
        raise ForbiddenError("Tenant account is suspended")
    return tenant
