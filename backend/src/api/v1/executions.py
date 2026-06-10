"""Generic execution API — query, cancel, and retry executions across all types."""

from uuid import UUID

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from src.core.security import get_current_user
from src.database import get_db
from src.models.execution import Execution, ExecutionLog
from src.models.tenant import User
from src.schemas.common import ApiResponse, PaginatedResponse
from src.schemas.execution import (
    ExecutionCancelResponse,
    ExecutionDetailResponse,
    ExecutionLogResponse,
    ExecutionResponse,
    ExecutionRetryResponse,
)
from src.utils.exceptions import NotFoundError

router = APIRouter()


@router.get("", response_model=ApiResponse[PaginatedResponse])
async def list_executions(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    target_type: str | None = None,
    target_id: UUID | None = None,
    status: str | None = None,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """List executions for the current tenant with optional filters."""
    query = select(Execution).where(Execution.tenant_id == user.tenant_id)
    count_query = select(func.count()).select_from(Execution).where(Execution.tenant_id == user.tenant_id)

    if target_type:
        query = query.where(Execution.target_type == target_type)
        count_query = count_query.where(Execution.target_type == target_type)
    if target_id:
        query = query.where(Execution.target_id == target_id)
        count_query = count_query.where(Execution.target_id == target_id)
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


@router.get("/{execution_id}", response_model=ApiResponse[ExecutionDetailResponse])
async def get_execution(
    execution_id: UUID,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Get execution detail with embedded logs."""
    result = await db.execute(
        select(Execution).where(
            Execution.id == execution_id,
            Execution.tenant_id == user.tenant_id,
        )
    )
    execution = result.scalar_one_or_none()
    if not execution:
        raise NotFoundError("Execution", str(execution_id))

    # Load logs
    logs_result = await db.execute(
        select(ExecutionLog)
        .where(ExecutionLog.execution_id == execution_id)
        .order_by(ExecutionLog.timestamp)
    )
    logs = logs_result.scalars().all()

    detail = ExecutionDetailResponse(
        id=execution.id,
        tenant_id=execution.tenant_id,
        target_type=execution.target_type,
        target_id=execution.target_id,
        trigger_type=execution.trigger_type,
        status=execution.status,
        input_data=execution.input_data,
        output_data=execution.output_data,
        error=execution.error,
        tokens_used=execution.tokens_used,
        cost=execution.cost,
        duration_ms=execution.duration_ms,
        retry_count=execution.retry_count,
        config_snapshot=execution.config_snapshot,
        started_at=execution.started_at,
        finished_at=execution.finished_at,
        created_by=execution.created_by,
        logs=[ExecutionLogResponse.model_validate(log) for log in logs],
    )
    return ApiResponse(data=detail)


@router.get("/{execution_id}/logs", response_model=ApiResponse[list[ExecutionLogResponse]])
async def get_execution_logs(
    execution_id: UUID,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Get logs for a specific execution."""
    # Verify ownership
    exec_result = await db.execute(
        select(Execution.id).where(
            Execution.id == execution_id,
            Execution.tenant_id == user.tenant_id,
        )
    )
    if not exec_result.scalar_one_or_none():
        raise NotFoundError("Execution", str(execution_id))

    logs = (await db.execute(
        select(ExecutionLog)
        .where(ExecutionLog.execution_id == execution_id)
        .order_by(ExecutionLog.timestamp)
    )).scalars().all()

    return ApiResponse(data=[ExecutionLogResponse.model_validate(log) for log in logs])


@router.post("/{execution_id}/cancel", response_model=ApiResponse[ExecutionCancelResponse])
async def cancel_execution(
    execution_id: UUID,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Cancel a running execution."""
    result = await db.execute(
        select(Execution).where(
            Execution.id == execution_id,
            Execution.tenant_id == user.tenant_id,
        )
    )
    execution = result.scalar_one_or_none()
    if not execution:
        raise NotFoundError("Execution", str(execution_id))

    if execution.status != "running":
        return ApiResponse(
            data=ExecutionCancelResponse(
                execution_id=execution_id,
                status=execution.status,
                message=f"Cannot cancel execution in '{execution.status}' status",
            ),
            message="Execution not running",
        )

    execution.status = "cancelled"
    from src.utils.helpers import utc_now
    execution.finished_at = utc_now()
    await db.flush()

    return ApiResponse(
        data=ExecutionCancelResponse(
            execution_id=execution_id,
            status="cancelled",
            message="Execution cancelled successfully",
        ),
        message="Execution cancelled",
    )


@router.post("/{execution_id}/retry", response_model=ApiResponse[ExecutionRetryResponse])
async def retry_execution(
    execution_id: UUID,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Retry a failed or cancelled execution — creates a new execution."""
    result = await db.execute(
        select(Execution).where(
            Execution.id == execution_id,
            Execution.tenant_id == user.tenant_id,
        )
    )
    original = result.scalar_one_or_none()
    if not original:
        raise NotFoundError("Execution", str(execution_id))

    if original.status not in ("failed", "cancelled"):
        return ApiResponse(
            data=ExecutionRetryResponse(
                execution_id=original.id,
                original_execution_id=original.id,
                status=original.status,
                message="Only failed or cancelled executions can be retried",
            ),
            message="Cannot retry",
        )

    # Increment retry count on original
    original.retry_count += 1
    await db.flush()

    # Dispatch new execution based on target_type
    from src.utils.helpers import utc_now

    target_type = original.target_type

    if target_type == "skill":
        from src.engine.skill_runner import execute_skill_task

        task = execute_skill_task.delay(
            skill_id=str(original.target_id),
            tenant_id=str(original.tenant_id),
            input_data=original.input_data,
            created_by=str(user.id),
        )
        new_execution_id = UUID(task.id) if task.id else original.id
        new_status = "running"

    elif target_type == "workflow":
        from src.engine.workflow.executor import execute_workflow_task

        task = execute_workflow_task.delay(
            workflow_id=str(original.target_id),
            tenant_id=str(original.tenant_id),
            input_data=original.input_data,
            created_by=str(user.id),
        )
        new_execution_id = UUID(task.id) if task.id else original.id
        new_status = "running"

    elif target_type == "agent":
        # Agent runner has no Celery task — create a pending execution record
        # for a worker to pick up
        new_exec = Execution(
            tenant_id=original.tenant_id,
            target_type=original.target_type,
            target_id=original.target_id,
            trigger_type="retry",
            status="pending",
            input_data=original.input_data,
            config_snapshot=original.config_snapshot,
            created_by=user.id,
        )
        db.add(new_exec)
        await db.flush()
        new_execution_id = new_exec.id
        new_status = "pending"

    else:
        return ApiResponse(
            data=ExecutionRetryResponse(
                execution_id=original.id,
                original_execution_id=original.id,
                status=original.status,
                message=f"Unsupported target_type for retry: {target_type}",
            ),
            message="Cannot retry",
        )

    return ApiResponse(
        data=ExecutionRetryResponse(
            execution_id=new_execution_id,
            original_execution_id=original.id,
            status=new_status,
            message="Execution retried — new execution started",
        ),
        message="Execution retried",
    )
