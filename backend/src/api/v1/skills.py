"""Skills API routes."""

from uuid import UUID

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from src.core.security import get_current_user
from src.database import get_db
from src.models.execution import Execution
from src.models.skill import Skill, SkillVersion
from src.models.tenant import User
from src.schemas.common import ApiResponse, PaginatedResponse
from src.schemas.execution import ExecutionResponse
from src.schemas.skill import (
    SkillCreate,
    SkillInvokeRequest,
    SkillResponse,
    SkillUpdate,
    SkillVersionCreate,
    SkillVersionResponse,
)
from src.utils.exceptions import NotFoundError

router = APIRouter(tags=["Skills"])


@router.get("", response_model=ApiResponse[PaginatedResponse])
async def list_skills(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    type: str | None = None,
    status: str | None = None,
    category: str | None = None,
    search: str | None = None,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """List skills for the current tenant."""
    query = select(Skill).where(Skill.tenant_id == user.tenant_id)
    count_query = select(func.count()).select_from(Skill).where(Skill.tenant_id == user.tenant_id)

    if type:
        query = query.where(Skill.type == type)
        count_query = count_query.where(Skill.type == type)
    if status:
        query = query.where(Skill.status == status)
        count_query = count_query.where(Skill.status == status)
    if category:
        query = query.where(Skill.category == category)
        count_query = count_query.where(Skill.category == category)
    if search:
        query = query.where(Skill.name.ilike(f"%{search}%"))
        count_query = count_query.where(Skill.name.ilike(f"%{search}%"))

    total = (await db.execute(count_query)).scalar() or 0
    skills = (await db.execute(
        query.order_by(Skill.updated_at.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    )).scalars().all()

    return ApiResponse(data=PaginatedResponse.create(
        items=[SkillResponse.model_validate(s) for s in skills],
        total=total, page=page, page_size=page_size,
    ))


@router.post("", response_model=ApiResponse[SkillResponse])
async def create_skill(
    body: SkillCreate,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Create a new skill."""
    skill = Skill(
        tenant_id=user.tenant_id,
        name=body.name,
        description=body.description,
        type=body.type,
        category=body.category,
        tags=body.tags,
        icon=body.icon,
        visibility=body.visibility,
        created_by=user.id,
    )
    db.add(skill)
    await db.flush()
    return ApiResponse(data=SkillResponse.model_validate(skill), message="Skill created")


@router.get("/{skill_id}", response_model=ApiResponse[SkillResponse])
async def get_skill(
    skill_id: UUID,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Get skill details."""
    result = await db.execute(
        select(Skill).where(Skill.id == skill_id, Skill.tenant_id == user.tenant_id)
    )
    skill = result.scalar_one_or_none()
    if not skill:
        raise NotFoundError("Skill", str(skill_id))
    return ApiResponse(data=SkillResponse.model_validate(skill))


@router.put("/{skill_id}", response_model=ApiResponse[SkillResponse])
async def update_skill(
    skill_id: UUID,
    body: SkillUpdate,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Update a skill."""
    result = await db.execute(
        select(Skill).where(Skill.id == skill_id, Skill.tenant_id == user.tenant_id)
    )
    skill = result.scalar_one_or_none()
    if not skill:
        raise NotFoundError("Skill", str(skill_id))

    update_data = body.model_dump(exclude_unset=True)
    for k, v in update_data.items():
        setattr(skill, k, v)
    await db.flush()
    await db.refresh(skill)
    return ApiResponse(data=SkillResponse.model_validate(skill), message="Skill updated")


@router.delete("/{skill_id}", response_model=ApiResponse)
async def delete_skill(
    skill_id: UUID,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Delete a skill."""
    result = await db.execute(
        select(Skill).where(Skill.id == skill_id, Skill.tenant_id == user.tenant_id)
    )
    skill = result.scalar_one_or_none()
    if not skill:
        raise NotFoundError("Skill", str(skill_id))
    await db.delete(skill)
    return ApiResponse(message="Skill deleted")


# ── Versions ──────────────────────────────────────────────────

@router.get("/{skill_id}/versions", response_model=ApiResponse[list[SkillVersionResponse]])
async def list_versions(
    skill_id: UUID,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """List all versions of a skill."""
    # Verify skill belongs to the current tenant before listing versions
    skill_result = await db.execute(
        select(Skill).where(Skill.id == skill_id, Skill.tenant_id == user.tenant_id)
    )
    if not skill_result.scalar_one_or_none():
        raise NotFoundError("Skill", str(skill_id))

    versions = (await db.execute(
        select(SkillVersion)
        .where(SkillVersion.skill_id == skill_id)
        .order_by(SkillVersion.version.desc())
    )).scalars().all()
    return ApiResponse(data=[SkillVersionResponse.model_validate(v) for v in versions])


@router.post("/{skill_id}/versions", response_model=ApiResponse[SkillVersionResponse])
async def create_version(
    skill_id: UUID,
    body: SkillVersionCreate,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Publish a new version of a skill."""
    result = await db.execute(
        select(Skill).where(Skill.id == skill_id, Skill.tenant_id == user.tenant_id)
    )
    skill = result.scalar_one_or_none()
    if not skill:
        raise NotFoundError("Skill", str(skill_id))

    new_version = skill.current_version + 1
    version = SkillVersion(
        skill_id=skill_id,
        version=new_version,
        config=body.config,
        input_schema=body.input_schema,
        output_schema=body.output_schema,
        changelog=body.changelog,
        created_by=user.id,
    )
    db.add(version)

    skill.current_version = new_version
    if skill.status == "draft":
        skill.status = "published"
    await db.flush()

    return ApiResponse(data=SkillVersionResponse.model_validate(version), message=f"Version {new_version} published")


@router.post("/{skill_id}/invoke", response_model=ApiResponse)
async def invoke_skill(
    skill_id: UUID,
    body: SkillInvokeRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Invoke a skill — supports both sync and async execution.

    - **sync** (default): Executes inline and returns the full result.
    - **async** (`async_mode=true`): Dispatches to Celery, returns execution_id immediately.
    """
    result = await db.execute(
        select(Skill).where(Skill.id == skill_id, Skill.tenant_id == user.tenant_id)
    )
    skill = result.scalar_one_or_none()
    if not skill:
        raise NotFoundError("Skill", str(skill_id))

    if body.async_mode:
        # Async: dispatch to Celery and return execution_id immediately
        from src.engine.skill_runner import execute_skill_task

        task = execute_skill_task.delay(
            skill_id=str(skill_id),
            tenant_id=str(user.tenant_id),
            input_data=body.input,
            version=body.version,
            created_by=str(user.id),
        )
        return ApiResponse(
            data={
                "execution_id": task.id,
                "status": "queued",
                "mode": "async",
            },
            message="Skill execution queued",
        )

    # Sync: execute inline
    from src.engine.skill_runner import SkillRunner
    runner = SkillRunner(db)
    execution = await runner.execute(
        skill_id=skill_id,
        tenant_id=user.tenant_id,
        input_data=body.input,
        version=body.version,
        created_by=user.id,
    )
    return ApiResponse(
        data={
            "execution_id": str(execution.id),
            "output": execution.output_data,
            "status": execution.status,
            "error": execution.error,
            "tokens_used": execution.tokens_used,
            "cost": execution.cost,
            "duration_ms": execution.duration_ms,
            "mode": "sync",
        },
        message=f"Skill {execution.status}",
    )


# ── Skill Execution History ────────────────────────────────────

@router.get("/{skill_id}/executions", response_model=ApiResponse[PaginatedResponse])
async def list_skill_executions(
    skill_id: UUID,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    status: str | None = None,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """List execution history for a specific skill."""
    # Verify skill ownership
    skill_result = await db.execute(
        select(Skill.id).where(Skill.id == skill_id, Skill.tenant_id == user.tenant_id)
    )
    if not skill_result.scalar_one_or_none():
        raise NotFoundError("Skill", str(skill_id))

    query = select(Execution).where(
        Execution.tenant_id == user.tenant_id,
        Execution.target_type == "skill",
        Execution.target_id == skill_id,
    )
    count_query = select(func.count()).select_from(Execution).where(
        Execution.tenant_id == user.tenant_id,
        Execution.target_type == "skill",
        Execution.target_id == skill_id,
    )

    if status:
        query = query.where(Execution.status == status)
        count_query = count_query.where(Execution.status == status)

    total = (await db.execute(count_query)).scalar() or 0
    executions = (await db.execute(
        query.order_by(Execution.started_at.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    )).scalars().all()

    return ApiResponse(data=PaginatedResponse.create(
        items=[ExecutionResponse.model_validate(e) for e in executions],
        total=total, page=page, page_size=page_size,
    ))
