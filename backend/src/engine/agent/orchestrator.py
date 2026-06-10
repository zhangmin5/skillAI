"""Multi-agent orchestrator — sequential, parallel, and hierarchical patterns."""

from typing import Any
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from src.engine.agent.runner import ReActRunner
from src.utils.logger import get_logger

logger = get_logger(__name__)


class AgentOrchestrator:
    """Orchestrates multiple agents working together.

    Patterns:
    - sequential: agents run one after another, output chains
    - parallel: agents run simultaneously on the same input
    - hierarchical: a coordinator agent delegates to sub-agents
    """

    def __init__(self, db: AsyncSession):
        self.db = db

    @staticmethod
    def _extract_final_answer(result: Any) -> str:
        """Extract the final answer content from an agent result.

        Agent results can be:
        - A list of event dicts (one with type == "final_answer")
        - A single dict with a "content" key
        - Anything else → empty string
        """
        if isinstance(result, list):
            final = next((e for e in result if e.get("type") == "final_answer"), {})
            return final.get("content", "")
        elif isinstance(result, dict):
            return result.get("content", "")
        return ""

    async def run_sequential(
        self,
        agent_ids: list[UUID],
        tenant_id: UUID,
        input_message: str,
        created_by: UUID | None = None,
    ) -> list[dict[str, Any]]:
        """Run agents sequentially — each agent receives the previous agent's output."""
        runner = ReActRunner(self.db)
        results = []
        current_message = input_message

        for agent_id in agent_ids:
            result = await runner.run(
                agent_id=agent_id,
                tenant_id=tenant_id,
                user_message=current_message,
                created_by=created_by,
            )

            # Extract the final answer for the next agent
            current_message = self._extract_final_answer(result)

            results.append({
                "agent_id": str(agent_id),
                "output": current_message,
            })

        return results

    async def run_parallel(
        self,
        agent_ids: list[UUID],
        tenant_id: UUID,
        input_message: str,
        created_by: UUID | None = None,
    ) -> list[dict[str, Any]]:
        """Run agents in parallel on the same input."""
        import asyncio

        runner = ReActRunner(self.db)
        tasks = [
            runner.run(
                agent_id=agent_id,
                tenant_id=tenant_id,
                user_message=input_message,
                created_by=created_by,
            )
            for agent_id in agent_ids
        ]

        responses = await asyncio.gather(*tasks, return_exceptions=True)

        results = []
        for agent_id, response in zip(agent_ids, responses):
            if isinstance(response, Exception):
                results.append({"agent_id": str(agent_id), "error": str(response)})
                continue

            content = self._extract_final_answer(response)
            results.append({"agent_id": str(agent_id), "output": content})

        return results

    async def run_hierarchical(
        self,
        coordinator_id: UUID,
        worker_ids: list[UUID],
        tenant_id: UUID,
        input_message: str,
        created_by: UUID | None = None,
    ) -> dict[str, Any]:
        """Run a coordinator agent that delegates to worker agents.

        The coordinator decides which workers to invoke and synthesizes their results.
        """
        runner = ReActRunner(self.db)

        # First, let the coordinator analyze the task
        coordinator_prompt = (
            f"{input_message}\n\n"
            f"You are a coordinator. You have {len(worker_ids)} worker agents available. "
            f"Analyze the task and provide a plan. Worker agent IDs: "
            f"{', '.join(str(wid) for wid in worker_ids)}"
        )

        coordinator_result = await runner.run(
            agent_id=coordinator_id,
            tenant_id=tenant_id,
            user_message=coordinator_prompt,
            created_by=created_by,
        )

        coordinator_output = self._extract_final_answer(coordinator_result)

        # Run all workers in parallel
        worker_results = await self.run_parallel(
            worker_ids, tenant_id, input_message, created_by
        )

        # Let coordinator synthesize
        synthesis_prompt = (
            f"Original task: {input_message}\n\n"
            f"Worker results:\n"
            + "\n".join(f"- Agent {r['agent_id']}: {r.get('output', r.get('error', 'N/A'))}" for r in worker_results)
            + "\n\nPlease synthesize these results into a final answer."
        )

        synthesis_result = await runner.run(
            agent_id=coordinator_id,
            tenant_id=tenant_id,
            user_message=synthesis_prompt,
            created_by=created_by,
        )

        final_answer = self._extract_final_answer(synthesis_result)

        return {
            "coordinator_output": coordinator_output,
            "worker_results": worker_results,
            "final_answer": final_answer,
        }
