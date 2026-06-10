"""Skill execution runner — supports API call, Prompt template, and custom code types."""

import asyncio
import json
import re
import time
from datetime import datetime, timezone
from typing import Any
from uuid import UUID, uuid4

import httpx
from celery import shared_task
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from src.core.events import Event, EventType, event_bus
from src.database import async_session_factory
from src.engine.cost_calculator import CostCalculator
from src.models.execution import Execution, ExecutionLog
from src.models.skill import Skill, SkillVersion
from src.models.model_provider import Model, ModelProvider
from src.gateway.providers.base import ChatMessage, ChatRequest, MessageRole
from src.utils.logger import get_logger
from src.utils.helpers import utc_now

logger = get_logger(__name__)

# Default execution timeout in seconds
DEFAULT_TIMEOUT = 300


class SkillRunner:
    """Runs a skill based on its type and configuration."""

    def __init__(self, db: AsyncSession):
        self.db = db

    async def execute(
        self,
        skill_id: UUID,
        tenant_id: UUID,
        input_data: dict[str, Any],
        version: int | None = None,
        created_by: UUID | None = None,
    ) -> Execution:
        """Execute a skill and return the execution record."""
        start_time = time.monotonic()

        # Load skill
        result = await self.db.execute(
            select(Skill).where(Skill.id == skill_id, Skill.tenant_id == tenant_id)
        )
        skill = result.scalar_one_or_none()
        if not skill:
            raise ValueError(f"Skill not found: {skill_id}")

        # Load version config
        if version is None:
            version = skill.current_version
        ver_result = await self.db.execute(
            select(SkillVersion).where(
                SkillVersion.skill_id == skill_id,
                SkillVersion.version == version,
            )
        )
        skill_version = ver_result.scalar_one_or_none()
        if not skill_version:
            raise ValueError(f"Version {version} not found for skill {skill_id}")

        config = skill_version.config
        skill_type = config.get("type", "api")
        timeout = config.get("timeout", DEFAULT_TIMEOUT)

        # Create execution record
        execution = Execution(
            tenant_id=tenant_id,
            target_type="skill",
            target_id=skill_id,
            trigger_type="api",
            status="running",
            input_data=input_data,
            config_snapshot=config,
            created_by=created_by,
        )
        self.db.add(execution)
        await self.db.flush()
        execution_id = execution.id

        await self._log(execution_id, "info", f"Skill execution started: {skill.name} v{version}")

        # Emit execution started event
        await event_bus.publish(Event(
            event_type=EventType.EXECUTION_STARTED,
            tenant_id=tenant_id,
            data={"target_type": "skill", "target_id": str(skill_id), "skill_name": skill.name, "version": version},
        ))

        try:
            # Run with timeout
            if skill_type == "prompt":
                output = await asyncio.wait_for(
                    self._run_prompt(tenant_id, config, input_data, execution_id),
                    timeout=timeout,
                )
            elif skill_type == "api":
                output = await asyncio.wait_for(
                    self._run_api(config, input_data, execution_id),
                    timeout=timeout,
                )
            elif skill_type == "code":
                output = await asyncio.wait_for(
                    self._run_code(config, input_data, execution_id),
                    timeout=timeout,
                )
            else:
                raise ValueError(f"Unknown skill type: {skill_type}")

            execution.status = "success"
            execution.output_data = output
            execution.finished_at = utc_now()

            await self._log(execution_id, "info", "Skill execution completed successfully")

            # Emit execution completed event
            await event_bus.publish(Event(
                event_type=EventType.EXECUTION_COMPLETED,
                tenant_id=tenant_id,
                data={"target_type": "skill", "target_id": str(skill_id), "execution_id": str(execution_id)},
            ))

        except asyncio.TimeoutError:
            await self._handle_failure(
                execution, execution_id, str(skill_id), "skill_execution_timeout",
                f"Execution timed out after {timeout}s", f"Execution timed out after {timeout}s",
            )

        except ValueError as e:
            await self._handle_failure(execution, execution_id, str(skill_id), None, e, f"Validation error: {e}")

        except httpx.TimeoutException as e:
            await self._handle_failure(execution, execution_id, str(skill_id), None, f"API request timed out: {e}", f"API request timed out: {e}")

        except httpx.HTTPStatusError as e:
            await self._handle_failure(
                execution, execution_id, str(skill_id), None,
                f"API returned {e.response.status_code}: {e.response.text[:500]}", f"API error: {e}",
            )

        except Exception as e:
            await self._handle_failure(execution, execution_id, str(skill_id), "skill_execution_failed", e, "Skill execution failed")

        # Emit execution failed event if status is failed
        if execution.status == "failed":
            await event_bus.publish(Event(
                event_type=EventType.EXECUTION_FAILED,
                tenant_id=tenant_id,
                data={"target_type": "skill", "target_id": str(skill_id), "execution_id": str(execution_id), "error": str(execution.error)},
            ))

        # Record duration
        elapsed_ms = int((time.monotonic() - start_time) * 1000)
        execution.duration_ms = elapsed_ms

        await self.db.flush()
        return execution

    async def _run_prompt(
        self,
        tenant_id: UUID,
        config: dict,
        input_data: dict[str, Any],
        execution_id: UUID,
    ) -> dict[str, Any]:
        """Execute a prompt-template skill — render template, call LLM."""
        template = config.get("template", "")
        model_id = config.get("model", "gpt-4o")
        temperature = config.get("temperature", 0.7)
        max_tokens = config.get("max_tokens", 4096)

        # Render template with input variables ({{variable_name}} syntax)
        prompt = self._render_template(template, input_data)

        await self._log(execution_id, "info", f"Prompt rendered ({len(prompt)} chars), calling model: {model_id}")

        # Find provider for the model
        provider, adapter = await self._get_provider_for_model(tenant_id, model_id)

        request = ChatRequest(
            messages=[ChatMessage(role=MessageRole.USER, content=prompt)],
            model=model_id,
            temperature=temperature,
            max_tokens=max_tokens,
        )

        response = await adapter.chat(request)
        content = response.choices[0].get("message", {}).get("content", "") if response.choices else ""
        usage = response.usage or {}
        total_tokens = usage.get("total_tokens", 0)
        prompt_tokens = usage.get("prompt_tokens", 0)
        completion_tokens = usage.get("completion_tokens", 0)

        # Calculate and record cost
        cost = CostCalculator.calculate(model_id, prompt_tokens, completion_tokens)

        # Update execution tokens and cost
        execution_result = await self.db.execute(select(Execution).where(Execution.id == execution_id))
        exec_obj = execution_result.scalar_one()
        exec_obj.tokens_used = total_tokens
        exec_obj.cost = cost

        await self._log(
            execution_id, "info",
            f"LLM response received: {total_tokens} tokens, cost: ${cost:.6f}",
        )

        return {
            "content": content,
            "model": response.model,
            "tokens": total_tokens,
            "cost": cost,
        }

    async def _run_api(
        self,
        config: dict,
        input_data: dict[str, Any],
        execution_id: UUID,
    ) -> dict[str, Any]:
        """Execute an API-call skill."""
        url = config.get("url", "")
        method = config.get("method", "POST").upper()
        headers = config.get("headers", {})
        timeout = config.get("timeout", 30)

        if not url:
            raise ValueError("API skill requires a 'url' in config")

        # Render URL with input variables
        url = self._render_template(url, input_data)

        await self._log(execution_id, "info", f"API call: {method} {url}")

        async with httpx.AsyncClient(timeout=timeout) as client:
            if method == "GET":
                resp = await client.get(url, params=input_data, headers=headers)
            elif method == "POST":
                body = self._render_json_template(config.get("body", {}), input_data)
                resp = await client.post(url, json=body, headers=headers)
            elif method == "PUT":
                body = self._render_json_template(config.get("body", {}), input_data)
                resp = await client.put(url, json=body, headers=headers)
            else:
                raise ValueError(f"Unsupported HTTP method: {method}")

        await self._log(execution_id, "info", f"API response: {resp.status_code}")

        if resp.status_code >= 400:
            raise ValueError(f"API returned error: {resp.status_code} {resp.text[:500]}")

        try:
            return resp.json()
        except Exception:
            return {"raw_response": resp.text}

    async def _run_code(
        self,
        config: dict,
        input_data: dict[str, Any],
        execution_id: UUID,
    ) -> dict[str, Any]:
        """Execute a custom-code skill (sandboxed Python).

        The code receives `input_data` as a dict and should return a dict.
        WARNING: In production, this should run in a sandboxed container.
        """
        code = config.get("code", "")
        if not code:
            raise ValueError("Code skill requires 'code' in config")

        await self._log(execution_id, "info", "Executing custom code")

        # Execute in a hardened sandbox
        from src.core.sandbox import run_sandboxed_code

        try:
            result = run_sandboxed_code(code, input_data)
            return result if isinstance(result, dict) else {"result": result}
        except ValueError:
            raise
        except Exception as e:
            raise ValueError(f"Code execution error: {e}")

    def _render_template(self, template: str, data: dict[str, Any]) -> str:
        """Render a template string by replacing {{key}} with values from data."""
        def replacer(match: re.Match) -> str:
            key = match.group(1).strip()
            value = data
            for part in key.split("."):
                if isinstance(value, dict):
                    value = value.get(part, "")
                else:
                    return match.group(0)
            return str(value)
        return re.sub(r"\{\{(\w+(?:\.\w+)*)\}\}", replacer, template)

    def _render_json_template(self, obj: Any, data: dict[str, Any]) -> Any:
        """Recursively render template strings in a JSON structure."""
        if isinstance(obj, str):
            return self._render_template(obj, data)
        elif isinstance(obj, dict):
            return {k: self._render_json_template(v, data) for k, v in obj.items()}
        elif isinstance(obj, list):
            return [self._render_json_template(item, data) for item in obj]
        return obj

    async def _get_provider_for_model(self, tenant_id: UUID, model_id: str):
        """Find the provider and adapter for a given model."""
        result = await self.db.execute(
            select(ModelProvider, Model)
            .join(Model, Model.provider_id == ModelProvider.id)
            .where(
                ModelProvider.tenant_id == tenant_id,
                Model.model_id == model_id,
                ModelProvider.status == "active",
            )
        )
        row = result.one_or_none()
        if not row:
            raise ValueError(f"No active provider for model: {model_id}")

        provider, model = row
        from src.gateway.resolver import build_provider
        adapter = build_provider(
            provider.provider_type,
            api_key=provider.api_key,
            base_url=provider.base_url,
            config=provider.config,
        )
        return provider, adapter

    async def _log(self, execution_id: UUID, level: str, message: str) -> None:
        """Write an execution log entry."""
        log = ExecutionLog(
            execution_id=execution_id,
            level=level,
            message=message,
        )
        self.db.add(log)
        await self.db.flush()

    async def _handle_failure(
        self,
        execution: Execution,
        execution_id: UUID,
        target_id: str,
        log_event: str | None,
        error: str | Exception,
        log_message: str,
    ) -> None:
        """Common failure handler — set status, error, timestamp, and log."""
        error_str = str(error)
        execution.status = "failed"
        execution.error = error_str
        execution.finished_at = utc_now()
        await self._log(execution_id, "error", log_message)
        if log_event:
            logger.error(log_event, target_id=target_id, error=error_str)


# ── Celery task wrapper ───────────────────────────────────────

@shared_task(bind=True, max_retries=3, default_retry_delay=5)
def execute_skill_task(
    self,
    skill_id: str,
    tenant_id: str,
    input_data: dict,
    version: int | None = None,
    created_by: str | None = None,
) -> dict:
    """Celery task to execute a skill asynchronously."""
    import asyncio

    async def _run():
        async with async_session_factory() as db:
            runner = SkillRunner(db)
            execution = await runner.execute(
                skill_id=UUID(skill_id),
                tenant_id=UUID(tenant_id),
                input_data=input_data,
                version=version,
                created_by=UUID(created_by) if created_by else None,
            )
            return {
                "execution_id": str(execution.id),
                "status": execution.status,
                "output": execution.output_data,
                "error": execution.error,
                "tokens_used": execution.tokens_used,
                "cost": execution.cost,
                "duration_ms": execution.duration_ms,
            }

    try:
        return asyncio.run(_run())
    except Exception as exc:
        # Only retry on transient errors, not on validation errors
        if isinstance(exc, (ValueError,)):
            raise
        self.retry(exc=exc)
