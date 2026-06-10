"""Workflow execution status and run history API."""

import json
from datetime import datetime, timezone
from typing import Any
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from src.core.security import get_current_user
from src.database import get_db
from src.models.execution import Execution, ExecutionLog
from src.models.workflow import Workflow, WorkflowVersion
from src.models.tenant import User
from src.schemas.common import ApiResponse, PaginatedResponse
from src.utils.exceptions import NotFoundError

router = APIRouter()


@router.get("/{workflow_id}/runs", response_model=ApiResponse)
async def list_workflow_runs(
    workflow_id: UUID,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    status: str | None = None,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """List execution runs for a workflow with node-level status."""
    # Verify workflow ownership
    wf_result = await db.execute(
        select(Workflow).where(Workflow.id == workflow_id, Workflow.tenant_id == user.tenant_id)
    )
    if not wf_result.scalar_one_or_none():
        raise NotFoundError("Workflow", str(workflow_id))

    query = select(Execution).where(
        Execution.target_type == "workflow",
        Execution.target_id == workflow_id,
        Execution.tenant_id == user.tenant_id,
    )
    count_q = select(func.count()).select_from(Execution).where(
        Execution.target_type == "workflow",
        Execution.target_id == workflow_id,
        Execution.tenant_id == user.tenant_id,
    )

    if status:
        query = query.where(Execution.status == status)
        count_q = count_q.where(Execution.status == status)

    total = (await db.execute(count_q)).scalar() or 0
    executions = (await db.execute(
        query.order_by(Execution.started_at.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    )).scalars().all()

    items = []
    for ex in executions:
        # Get logs for this execution to build node-level status
        logs_result = await db.execute(
            select(ExecutionLog).where(ExecutionLog.execution_id == ex.id).order_by(ExecutionLog.timestamp)
        )
        logs = logs_result.scalars().all()

        node_status = []
        for log in logs:
            if log.node_id:
                node_status.append({
                    "node_id": log.node_id,
                    "level": log.level,
                    "message": log.message,
                    "timestamp": str(log.timestamp),
                    "data": log.data,
                })

        duration = None
        if ex.started_at and ex.finished_at:
            duration = (ex.finished_at - ex.started_at).total_seconds()

        items.append({
            "id": str(ex.id),
            "status": ex.status,
            "trigger_type": ex.trigger_type,
            "input": ex.input_data,
            "output": ex.output_data,
            "error": ex.error,
            "tokens_used": ex.tokens_used,
            "cost": ex.cost,
            "started_at": str(ex.started_at) if ex.started_at else None,
            "finished_at": str(ex.finished_at) if ex.finished_at else None,
            "duration_seconds": duration,
            "node_status": node_status,
        })

    return ApiResponse(data={"items": items, "total": total, "page": page, "page_size": page_size})


@router.get("/{workflow_id}/runs/{run_id}/detail", response_model=ApiResponse)
async def get_run_detail(
    workflow_id: UUID,
    run_id: UUID,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Get detailed execution info for a specific run, including full node-level results."""
    result = await db.execute(
        select(Execution).where(
            Execution.id == run_id,
            Execution.target_type == "workflow",
            Execution.target_id == workflow_id,
            Execution.tenant_id == user.tenant_id,
        )
    )
    execution = result.scalar_one_or_none()
    if not execution:
        raise NotFoundError("Execution", str(run_id))

    # Get all logs organized by node
    logs_result = await db.execute(
        select(ExecutionLog).where(ExecutionLog.execution_id == run_id).order_by(ExecutionLog.timestamp)
    )
    logs = logs_result.scalars().all()

    nodes_map: dict[str, Any] = {}
    for log in logs:
        nid = log.node_id or "system"
        if nid not in nodes_map:
            nodes_map[nid] = {"logs": [], "status": "unknown", "output": None}
        nodes_map[nid]["logs"].append({
            "level": log.level,
            "message": log.message,
            "timestamp": str(log.timestamp),
        })
        if log.level == "error":
            nodes_map[nid]["status"] = "failed"
        elif log.level == "info" and "completed" in (log.message or ""):
            nodes_map[nid]["status"] = "success"
        elif log.level == "warn":
            nodes_map[nid]["status"] = "warning"

    # Extract node outputs from execution output_data
    node_outputs = execution.output_data or {}

    duration = None
    if execution.started_at and execution.finished_at:
        duration = (execution.finished_at - execution.started_at).total_seconds()

    return ApiResponse(data={
        "id": str(execution.id),
        "workflow_id": str(workflow_id),
        "status": execution.status,
        "trigger_type": execution.trigger_type,
        "input": execution.input_data,
        "output": execution.output_data,
        "error": execution.error,
        "tokens_used": execution.tokens_used,
        "cost": execution.cost,
        "started_at": str(execution.started_at) if execution.started_at else None,
        "finished_at": str(execution.finished_at) if execution.finished_at else None,
        "duration_seconds": duration,
        "nodes": nodes_map,
        "node_outputs": node_outputs,
    })
