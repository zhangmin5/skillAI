"""Workflows API routes."""

from uuid import UUID

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from src.core.security import get_current_user
from src.database import get_db
from src.models.tenant import User
from src.models.workflow import Workflow, WorkflowVersion
from src.schemas.common import ApiResponse, PaginatedResponse
from src.schemas.workflow import (
    WorkflowCreate,
    WorkflowResponse,
    WorkflowRunRequest,
    WorkflowUpdate,
    WorkflowVersionCreate,
    WorkflowVersionResponse,
)
from src.utils.exceptions import NotFoundError

router = APIRouter(tags=["Workflows"])


@router.get("", response_model=ApiResponse[PaginatedResponse])
async def list_workflows(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    status: str | None = None,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """List workflows for the current tenant."""
    query = select(Workflow).where(Workflow.tenant_id == user.tenant_id)
    count_query = select(func.count()).select_from(Workflow).where(Workflow.tenant_id == user.tenant_id)

    if status:
        query = query.where(Workflow.status == status)
        count_query = count_query.where(Workflow.status == status)

    total = (await db.execute(count_query)).scalar() or 0
    workflows = (await db.execute(
        query.order_by(Workflow.updated_at.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    )).scalars().all()

    return ApiResponse(data=PaginatedResponse.create(
        items=[WorkflowResponse.model_validate(w) for w in workflows],
        total=total, page=page, page_size=page_size,
    ))


@router.post("", response_model=ApiResponse[WorkflowResponse])
async def create_workflow(
    body: WorkflowCreate,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Create a new workflow."""
    workflow = Workflow(
        tenant_id=user.tenant_id,
        name=body.name,
        description=body.description,
        trigger_type=body.trigger_type,
        trigger_config=body.trigger_config,
        icon=body.icon,
        created_by=user.id,
    )
    db.add(workflow)
    await db.flush()
    return ApiResponse(data=WorkflowResponse.model_validate(workflow), message="Workflow created")


@router.get("/{workflow_id}", response_model=ApiResponse[WorkflowResponse])
async def get_workflow(
    workflow_id: UUID,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Get workflow details."""
    result = await db.execute(
        select(Workflow).where(Workflow.id == workflow_id, Workflow.tenant_id == user.tenant_id)
    )
    workflow = result.scalar_one_or_none()
    if not workflow:
        raise NotFoundError("Workflow", str(workflow_id))
    return ApiResponse(data=WorkflowResponse.model_validate(workflow))


@router.put("/{workflow_id}", response_model=ApiResponse[WorkflowResponse])
async def update_workflow(
    workflow_id: UUID,
    body: WorkflowUpdate,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Update a workflow."""
    result = await db.execute(
        select(Workflow).where(Workflow.id == workflow_id, Workflow.tenant_id == user.tenant_id)
    )
    workflow = result.scalar_one_or_none()
    if not workflow:
        raise NotFoundError("Workflow", str(workflow_id))

    for k, v in body.model_dump(exclude_unset=True).items():
        setattr(workflow, k, v)
    await db.flush()
    await db.refresh(workflow)
    return ApiResponse(data=WorkflowResponse.model_validate(workflow), message="Workflow updated")


@router.delete("/{workflow_id}", response_model=ApiResponse)
async def delete_workflow(
    workflow_id: UUID,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Delete a workflow."""
    result = await db.execute(
        select(Workflow).where(Workflow.id == workflow_id, Workflow.tenant_id == user.tenant_id)
    )
    workflow = result.scalar_one_or_none()
    if not workflow:
        raise NotFoundError("Workflow", str(workflow_id))
    await db.delete(workflow)
    return ApiResponse(message="Workflow deleted")


# ── Versions ──────────────────────────────────────────────────

@router.get("/{workflow_id}/versions", response_model=ApiResponse[list[WorkflowVersionResponse]])
async def list_versions(
    workflow_id: UUID,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """List all versions of a workflow."""
    versions = (await db.execute(
        select(WorkflowVersion)
        .where(WorkflowVersion.workflow_id == workflow_id)
        .order_by(WorkflowVersion.version.desc())
    )).scalars().all()
    return ApiResponse(data=[WorkflowVersionResponse.model_validate(v) for v in versions])


@router.post("/{workflow_id}/versions", response_model=ApiResponse[WorkflowVersionResponse])
async def create_version(
    workflow_id: UUID,
    body: WorkflowVersionCreate,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Publish a new workflow version with DAG config."""
    result = await db.execute(
        select(Workflow).where(Workflow.id == workflow_id, Workflow.tenant_id == user.tenant_id)
    )
    workflow = result.scalar_one_or_none()
    if not workflow:
        raise NotFoundError("Workflow", str(workflow_id))

    new_version = workflow.current_version + 1
    version = WorkflowVersion(
        workflow_id=workflow_id,
        version=new_version,
        dag_config=body.dag_config.model_dump(),
        changelog=body.changelog,
        created_by=user.id,
    )
    db.add(version)
    workflow.current_version = new_version
    if workflow.status == "draft":
        workflow.status = "published"
    await db.flush()

    return ApiResponse(data=WorkflowVersionResponse.model_validate(version), message=f"Version {new_version} published")


@router.post("/{workflow_id}/run", response_model=ApiResponse)
async def run_workflow(
    workflow_id: UUID,
    body: WorkflowRunRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Trigger a workflow run — executes DAG engine."""
    result = await db.execute(
        select(Workflow).where(Workflow.id == workflow_id, Workflow.tenant_id == user.tenant_id)
    )
    workflow = result.scalar_one_or_none()
    if not workflow:
        raise NotFoundError("Workflow", str(workflow_id))

    from src.engine.workflow.executor import DAGExecutor
    executor = DAGExecutor(db)
    execution = await executor.execute(
        workflow_id=workflow_id,
        tenant_id=user.tenant_id,
        input_data=body.input_data,
        version=body.version,
        created_by=user.id,
    )
    return ApiResponse(
        data={
            "execution_id": str(execution.id),
            "status": execution.status,
            "output": execution.output_data,
            "tokens_used": execution.tokens_used,
        },
        message=f"Workflow {execution.status}",
    )
