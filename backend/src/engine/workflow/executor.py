"""DAG workflow executor — topological sort with parallel execution."""

import asyncio
from collections import defaultdict
from datetime import datetime, timezone
from typing import Any
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from src.core.events import Event, EventType, event_bus
from src.database import async_session_factory
from src.engine.workflow.context import WorkflowContext
from src.engine.workflow.nodes import create_node
from src.engine.cost_calculator import CostCalculator
from src.models.execution import Execution, ExecutionLog
from src.models.workflow import Workflow, WorkflowVersion
from src.utils.helpers import utc_now
from src.utils.logger import get_logger

logger = get_logger(__name__)


class DAGExecutor:
    """Executes a workflow DAG.

    - Topologically sorts nodes into execution levels
    - Runs nodes in the same level in parallel (asyncio.gather)
    - Passes data between nodes via WorkflowContext
    - Supports retry and timeout per node
    """

    def __init__(self, db: AsyncSession):
        self.db = db

    async def execute(
        self,
        workflow_id: UUID,
        tenant_id: UUID,
        input_data: dict[str, Any],
        version: int | None = None,
        created_by: UUID | None = None,
    ) -> Execution:
        """Execute a workflow and return the execution record."""
        # Load workflow
        wf_result = await self.db.execute(
            select(Workflow).where(Workflow.id == workflow_id, Workflow.tenant_id == tenant_id)
        )
        workflow = wf_result.scalar_one_or_none()
        if not workflow:
            raise ValueError(f"Workflow not found: {workflow_id}")

        # Load version
        if version is None:
            version = workflow.current_version
        ver_result = await self.db.execute(
            select(WorkflowVersion).where(
                WorkflowVersion.workflow_id == workflow_id,
                WorkflowVersion.version == version,
            )
        )
        wf_version = ver_result.scalar_one_or_none()
        if not wf_version:
            raise ValueError(f"Version {version} not found")

        dag = wf_version.dag_config
        nodes = dag.get("nodes", [])
        edges = dag.get("edges", [])

        # Create execution record
        execution = Execution(
            tenant_id=tenant_id,
            target_type="workflow",
            target_id=workflow_id,
            trigger_type="api",
            status="running",
            input_data=input_data,
            created_by=created_by,
        )
        self.db.add(execution)
        await self.db.flush()

        ctx = WorkflowContext(input_data=input_data)
        await self._log(execution.id, "info", f"Workflow started: {workflow.name} v{version}, {len(nodes)} nodes")

        # Emit execution started event
        await event_bus.publish(Event(
            event_type=EventType.EXECUTION_STARTED,
            tenant_id=tenant_id,
            data={"target_type": "workflow", "target_id": str(workflow_id), "workflow_name": workflow.name, "version": version},
        ))

        try:
            # Build adjacency and compute execution levels
            levels = self._topological_sort(nodes, edges)

            total_tokens = 0
            total_cost = 0.0

            for level_idx, level_nodes in enumerate(levels):
                await self._log(execution.id, "info", f"Executing level {level_idx}: {len(level_nodes)} nodes")

                tasks = [
                    self._execute_node(execution.id, node_def, ctx, tenant_id)
                    for node_def in level_nodes
                ]
                results = await asyncio.gather(*tasks, return_exceptions=True)

                for node_def, result in zip(level_nodes, results):
                    node_id = node_def["id"]
                    if isinstance(result, Exception):
                        await self._log(execution.id, "error", f"Node {node_id} failed: {result}")
                        raise result

                    output = result
                    ctx.set_node_output(node_id, output)
                    total_tokens += output.get("tokens", 0)
                    # Calculate and accumulate cost for this node
                    node_model = output.get("model", "unknown")
                    node_cost = CostCalculator.calculate(
                        model_id=node_model,
                        prompt_tokens=0,
                        completion_tokens=0,
                    )
                    # If output includes token breakdown, use it for accurate cost
                    if isinstance(output.get("usage"), dict):
                        node_cost = CostCalculator.calculate_from_usage(node_model, output["usage"])
                    elif output.get("tokens", 0) > 0:
                        # Rough estimate: assume 50/50 split if only total tokens known
                        half = output["tokens"] // 2
                        node_cost = CostCalculator.calculate(node_model, half, half)
                    total_cost += node_cost

                    await self._log(
                        execution.id, "info",
                        f"Node {node_id} completed: {list(output.keys())}",
                        {"node_id": node_id, "output_keys": list(output.keys())},
                    )

            # Collect final output from the last node(s)
            last_level = levels[-1] if levels else []
            if last_level:
                final_node = last_level[-1]
                final_output = ctx.get_node_output(final_node["id"])
            else:
                final_output = {}

            execution.status = "success"
            execution.output_data = final_output
            execution.tokens_used = total_tokens
            execution.cost = total_cost
            execution.finished_at = utc_now()
            await self._log(execution.id, "info", "Workflow completed successfully")

            # Emit execution completed event
            await event_bus.publish(Event(
                event_type=EventType.EXECUTION_COMPLETED,
                tenant_id=tenant_id,
                data={"target_type": "workflow", "target_id": str(workflow_id), "execution_id": str(execution.id)},
            ))

        except Exception as e:
            execution.status = "failed"
            execution.error = str(e)
            execution.finished_at = utc_now()
            await self._log(execution.id, "error", f"Workflow failed: {e}")
            logger.error("workflow_execution_failed", workflow_id=str(workflow_id), error=str(e))

            # Emit execution failed event
            await event_bus.publish(Event(
                event_type=EventType.EXECUTION_FAILED,
                tenant_id=tenant_id,
                data={"target_type": "workflow", "target_id": str(workflow_id), "execution_id": str(execution.id), "error": str(e)},
            ))

        await self.db.flush()
        return execution

    async def _execute_node(
        self,
        execution_id: UUID,
        node_def: dict,
        context: WorkflowContext,
        tenant_id: UUID,
    ) -> dict[str, Any]:
        """Execute a single node with retry and timeout."""
        node_id = node_def["id"]
        node_type = node_def.get("type", "io")
        config = node_def.get("config", {})

        max_retries = config.get("retries", 0)
        timeout_seconds = config.get("timeout", 120)

        node = create_node(node_id, node_type, config)

        last_error = None
        for attempt in range(max_retries + 1):
            try:
                result = await asyncio.wait_for(
                    node.execute(context, self.db, tenant_id),
                    timeout=timeout_seconds,
                )
                return result
            except asyncio.TimeoutError:
                last_error = TimeoutError(f"Node {node_id} timed out after {timeout_seconds}s")
                await self._log(execution_id, "warn", f"Node {node_id} timeout (attempt {attempt + 1})")
            except Exception as e:
                last_error = e
                if attempt < max_retries:
                    import asyncio as aio
                    await aio.sleep(2 ** attempt)  # exponential backoff

        raise last_error or RuntimeError(f"Node {node_id} failed with no error")

    def _topological_sort(self, nodes: list[dict], edges: list[dict]) -> list[list[dict]]:
        """Topologically sort nodes into parallel execution levels.

        Returns a list of levels, where each level is a list of node dicts
        that can be executed in parallel.
        """
        node_map = {n["id"]: n for n in nodes}
        in_degree: dict[str, int] = {n["id"]: 0 for n in nodes}
        dependents: dict[str, list[str]] = defaultdict(list)

        for edge in edges:
            source = edge["source"]
            target = edge["target"]
            if source in in_degree and target in in_degree:
                in_degree[target] += 1
                dependents[source].append(target)

        levels: list[list[dict]] = []
        queue = [nid for nid, deg in in_degree.items() if deg == 0]

        while queue:
            level = [node_map[nid] for nid in queue if nid in node_map]
            if level:
                levels.append(level)

            next_queue = []
            for nid in queue:
                for dep in dependents[nid]:
                    in_degree[dep] -= 1
                    if in_degree[dep] == 0:
                        next_queue.append(dep)
            queue = next_queue

        # Cycle detection: if we didn't visit all nodes, there's a cycle
        visited_ids = set()
        for level in levels:
            for node in level:
                visited_ids.add(node["id"])
        all_node_ids = {n["id"] for n in nodes}
        if visited_ids != all_node_ids:
            cycle_nodes = all_node_ids - visited_ids
            raise ValueError(
                f"Cycle detected in workflow DAG involving nodes: {cycle_nodes}"
            )

        return levels

    async def _log(
        self,
        execution_id: UUID,
        level: str,
        message: str,
        data: dict | None = None,
    ) -> None:
        log = ExecutionLog(
            execution_id=execution_id,
            level=level,
            message=message,
            data=data,
        )
        self.db.add(log)
        await self.db.flush()


# ── Celery task wrapper ───────────────────────────────────────

from celery import shared_task


@shared_task(bind=True, max_retries=2, default_retry_delay=10)
def execute_workflow_task(
    self,
    workflow_id: str,
    tenant_id: str,
    input_data: dict,
    version: int | None = None,
    created_by: str | None = None,
) -> dict:
    """Celery task to execute a workflow asynchronously."""
    import asyncio

    async def _run():
        async with async_session_factory() as db:
            executor = DAGExecutor(db)
            execution = await executor.execute(
                workflow_id=UUID(workflow_id),
                tenant_id=UUID(tenant_id),
                input_data=input_data,
                version=version,
                created_by=UUID(created_by) if created_by else None,
            )
            return {
                "execution_id": str(execution.id),
                "status": execution.status,
                "output": execution.output_data,
                "tokens_used": execution.tokens_used,
            }

    try:
        return asyncio.run(_run())
    except Exception as exc:
        self.retry(exc=exc)
