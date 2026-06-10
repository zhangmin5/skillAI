"""Workflow node type implementations."""

import json
from abc import ABC, abstractmethod
from typing import Any
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from src.engine.workflow.context import WorkflowContext
from src.gateway.providers.base import ChatMessage, ChatRequest, MessageRole
from src.utils.logger import get_logger

logger = get_logger(__name__)


class BaseNode(ABC):
    """Base class for all workflow node types."""

    node_type: str = "base"

    def __init__(self, node_id: str, config: dict[str, Any]):
        self.node_id = node_id
        self.config = config

    @abstractmethod
    async def execute(self, context: WorkflowContext, db: AsyncSession, tenant_id: UUID) -> dict[str, Any]:
        """Execute the node and return its output."""
        ...


class LLMNode(BaseNode):
    """Calls an LLM with a rendered prompt."""

    node_type = "llm"

    async def execute(self, context: WorkflowContext, db: AsyncSession, tenant_id: UUID) -> dict[str, Any]:
        model_id = self.config.get("model", "gpt-4o")
        prompt_template = self.config.get("prompt", "")
        system_prompt = self.config.get("system_prompt", "")
        temperature = self.config.get("temperature", 0.7)
        max_tokens = self.config.get("max_tokens", 4096)

        # Resolve template variables
        prompt = context.resolve(prompt_template) if prompt_template else ""
        resolved_system = context.resolve(system_prompt) if system_prompt else ""

        # Get provider
        from src.models.model_provider import Model, ModelProvider
        result = await db.execute(
            select(ModelProvider, Model)
            .join(Model, Model.provider_id == ModelProvider.id)
            .where(ModelProvider.tenant_id == tenant_id, Model.model_id == model_id, ModelProvider.status == "active")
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

        messages = []
        if resolved_system:
            messages.append(ChatMessage(role=MessageRole.SYSTEM, content=resolved_system))
        messages.append(ChatMessage(role=MessageRole.USER, content=prompt))

        request = ChatRequest(
            messages=messages,
            model=model_id,
            temperature=temperature,
            max_tokens=max_tokens,
        )

        response = await adapter.chat(request)
        content = response.choices[0].get("message", {}).get("content", "") if response.choices else ""

        return {
            "content": content,
            "model": response.model,
            "tokens": response.usage.get("total_tokens", 0),
        }


class ToolNode(BaseNode):
    """Calls an external API (tool)."""

    node_type = "tool"

    async def execute(self, context: WorkflowContext, db: AsyncSession, tenant_id: UUID) -> dict[str, Any]:
        import httpx

        url_template = self.config.get("url", "")
        method = self.config.get("method", "GET").upper()
        headers = self.config.get("headers", {})
        body_template = self.config.get("body", {})
        timeout = self.config.get("timeout", 30)

        url = context.resolve(url_template)

        async with httpx.AsyncClient(timeout=timeout) as client:
            if method == "GET":
                resp = await client.get(url, headers=headers)
            elif method == "POST":
                body = context.resolve_in_dict(body_template) if isinstance(body_template, dict) else {}
                resp = await client.post(url, json=body, headers=headers)
            elif method == "PUT":
                body = context.resolve_in_dict(body_template) if isinstance(body_template, dict) else {}
                resp = await client.put(url, json=body, headers=headers)
            else:
                raise ValueError(f"Unsupported method: {method}")

        if resp.status_code >= 400:
            raise ValueError(f"Tool API error: {resp.status_code}")

        try:
            data = resp.json()
        except Exception:
            data = {"raw": resp.text}

        return {"status_code": resp.status_code, "data": data}


class ConditionNode(BaseNode):
    """Evaluates a condition and returns which branch to take."""

    node_type = "condition"

    async def execute(self, context: WorkflowContext, db: AsyncSession, tenant_id: UUID) -> dict[str, Any]:
        condition_type = self.config.get("type", "expression")
        expression = self.config.get("expression", "")

        if condition_type == "expression":
            result = self._evaluate_expression(expression, context)
        elif condition_type == "json_path":
            result = self._evaluate_json_path(expression, context)
        else:
            result = False

        return {"result": result, "branch": "true" if result else "false"}

    def _evaluate_expression(self, expr: str, context: WorkflowContext) -> bool:
        resolved = context.resolve(expr)
        if isinstance(resolved, bool):
            return resolved
        if isinstance(resolved, str):
            return resolved.lower() not in ("false", "0", "", "none", "null")
        return bool(resolved)

    def _evaluate_json_path(self, path: str, context: WorkflowContext) -> bool:
        value = context.resolve(path)
        return bool(value)


class TransformNode(BaseNode):
    """Transforms data using JQ-like operations or simple mappings."""

    node_type = "transform"

    async def execute(self, context: WorkflowContext, db: AsyncSession, tenant_id: UUID) -> dict[str, Any]:
        transform_type = self.config.get("type", "mapping")
        mapping = self.config.get("mapping", {})

        if transform_type == "mapping":
            return context.resolve_in_dict(mapping)
        elif transform_type == "json_extract":
            source_path = self.config.get("source", "")
            value = context.resolve(source_path)
            return {"extracted": value}
        else:
            return {"raw": context.snapshot()}


class CodeNode(BaseNode):
    """Executes custom Python code."""

    node_type = "code"

    async def execute(self, context: WorkflowContext, db: AsyncSession, tenant_id: UUID) -> dict[str, Any]:
        code = self.config.get("code", "")
        if not code:
            return {}

        input_data = context.get_input()

        # Execute in a hardened sandbox
        from src.core.sandbox import run_sandboxed_code

        # Merge context snapshot into input_data so sandbox code can access it
        input_data = {**input_data, "_context": context.snapshot()}
        result = run_sandboxed_code(code, input_data)
        return result if isinstance(result, dict) else {"result": result}


class IONode(BaseNode):
    """Input/Output node — reads input or produces output."""

    node_type = "io"

    async def execute(self, context: WorkflowContext, db: AsyncSession, tenant_id: UUID) -> dict[str, Any]:
        io_type = self.config.get("io_type", "input")
        if io_type == "input":
            fields = self.config.get("fields", {})
            return context.resolve_in_dict(fields) if fields else context.get_input()
        else:
            # Output node — just pass through
            mapping = self.config.get("mapping", {})
            if mapping:
                return context.resolve_in_dict(mapping)
            return {"output": "ok"}


# ── Node registry ─────────────────────────────────────────────

NODE_REGISTRY: dict[str, type[BaseNode]] = {
    "llm": LLMNode,
    "tool": ToolNode,
    "condition": ConditionNode,
    "transform": TransformNode,
    "code": CodeNode,
    "io": IONode,
}


def create_node(node_id: str, node_type: str, config: dict[str, Any]) -> BaseNode:
    """Factory: create a node instance by type."""
    cls = NODE_REGISTRY.get(node_type)
    if not cls:
        raise ValueError(f"Unknown node type: {node_type}")
    return cls(node_id=node_id, config=config)
