"""Tool registry — built-in tools + custom tool registration."""

import json
from abc import ABC, abstractmethod
from typing import Any

import httpx

from src.utils.logger import get_logger

logger = get_logger(__name__)


class ToolDefinition:
    """Defines a tool that an agent can call."""

    def __init__(self, name: str, description: str, parameters: dict, handler: "BaseTool"):
        self.name = name
        self.description = description
        self.parameters = parameters  # JSON Schema
        self.handler = handler

    def to_openai_format(self) -> dict:
        """Convert to OpenAI function calling format."""
        return {
            "type": "function",
            "function": {
                "name": self.name,
                "description": self.description,
                "parameters": self.parameters,
            },
        }


class BaseTool(ABC):
    """Base class for agent tools."""

    @abstractmethod
    async def execute(self, **kwargs) -> str:
        """Execute the tool with the given arguments. Returns a string result."""
        ...


class HttpRequestTool(BaseTool):
    """Make HTTP requests to external APIs."""

    async def execute(self, **kwargs) -> str:
        url = kwargs.get("url", "")
        method = kwargs.get("method", "GET").upper()
        headers = kwargs.get("headers", {})
        body = kwargs.get("body")
        timeout = kwargs.get("timeout", 30)

        async with httpx.AsyncClient(timeout=timeout) as client:
            if method == "GET":
                resp = await client.get(url, headers=headers)
            elif method == "POST":
                resp = await client.post(url, json=body, headers=headers)
            elif method == "PUT":
                resp = await client.put(url, json=body, headers=headers)
            elif method == "DELETE":
                resp = await client.delete(url, headers=headers)
            else:
                return json.dumps({"error": f"Unsupported method: {method}"})

            try:
                data = resp.json()
            except Exception:
                data = resp.text
            return json.dumps({"status_code": resp.status_code, "data": data})


class CodeExecutionTool(BaseTool):
    """Execute simple Python code. WARNING: not sandboxed in dev."""

    async def execute(self, **kwargs) -> str:
        code = kwargs.get("code", "")
        if not code:
            return json.dumps({"error": "No code provided"})

        # Execute in a hardened sandbox
        from src.core.sandbox import run_sandboxed_code

        try:
            result = run_sandboxed_code(code, {})
            return json.dumps({"result": result})
        except Exception as e:
            return json.dumps({"error": str(e)})


class TextProcessingTool(BaseTool):
    """Text processing utilities: extract, summarize, transform."""

    async def execute(self, **kwargs) -> str:
        operation = kwargs.get("operation", "extract")
        text = kwargs.get("text", "")

        if operation == "extract_json":
            import re
            match = re.search(r'\{[\s\S]*\}|\[[\s\S]*\]', text)
            return match.group(0) if match else json.dumps({"error": "No JSON found"})
        elif operation == "word_count":
            words = len(text.split())
            chars = len(text)
            return json.dumps({"words": words, "characters": chars})
        elif operation == "truncate":
            max_length = kwargs.get("max_length", 500)
            truncated = text[:max_length] + "..." if len(text) > max_length else text
            return json.dumps({"text": truncated, "truncated": len(text) > max_length})
        else:
            return json.dumps({"error": f"Unknown operation: {operation}"})


class KnowledgeSearchTool(BaseTool):
    """Search knowledge base (placeholder for vector DB integration)."""

    async def execute(self, **kwargs) -> str:
        query = kwargs.get("query", "")
        top_k = kwargs.get("top_k", 5)
        # In production, this queries pgvector
        return json.dumps({
            "query": query,
            "results": [],
            "message": "Knowledge search not yet connected to vector DB (Phase 5)",
        })


# ── Tool Registry ─────────────────────────────────────────────

BUILTIN_TOOLS: dict[str, ToolDefinition] = {}


def _register_builtin_tools():
    """Register all built-in tools."""
    tools = [
        ToolDefinition(
            name="http_request",
            description="Make an HTTP request to an external API. Supports GET, POST, PUT, DELETE methods.",
            parameters={
                "type": "object",
                "properties": {
                    "url": {"type": "string", "description": "The URL to request"},
                    "method": {"type": "string", "enum": ["GET", "POST", "PUT", "DELETE"], "default": "GET"},
                    "headers": {"type": "object", "description": "Request headers"},
                    "body": {"type": "object", "description": "Request body (for POST/PUT)"},
                    "timeout": {"type": "integer", "default": 30},
                },
                "required": ["url"],
            },
            handler=HttpRequestTool(),
        ),
        ToolDefinition(
            name="code_execution",
            description="Execute a Python code snippet and return the result. The variable 'result' is returned.",
            parameters={
                "type": "object",
                "properties": {
                    "code": {"type": "string", "description": "Python code to execute"},
                },
                "required": ["code"],
            },
            handler=CodeExecutionTool(),
        ),
        ToolDefinition(
            name="text_processing",
            description="Process text: extract JSON, count words, truncate, etc.",
            parameters={
                "type": "object",
                "properties": {
                    "operation": {"type": "string", "enum": ["extract_json", "word_count", "truncate"]},
                    "text": {"type": "string", "description": "Input text"},
                    "max_length": {"type": "integer", "default": 500},
                },
                "required": ["operation", "text"],
            },
            handler=TextProcessingTool(),
        ),
        ToolDefinition(
            name="knowledge_search",
            description="Search the knowledge base for relevant information.",
            parameters={
                "type": "object",
                "properties": {
                    "query": {"type": "string", "description": "Search query"},
                    "top_k": {"type": "integer", "default": 5},
                },
                "required": ["query"],
            },
            handler=KnowledgeSearchTool(),
        ),
    ]

    for tool in tools:
        BUILTIN_TOOLS[tool.name] = tool


_register_builtin_tools()


def get_tool(name: str) -> ToolDefinition | None:
    """Get a tool by name."""
    return BUILTIN_TOOLS.get(name)


def list_tools() -> list[ToolDefinition]:
    """List all registered tools."""
    return list(BUILTIN_TOOLS.values())


def get_tools_as_openai_format(tool_names: list[str] | None = None) -> list[dict]:
    """Get tools in OpenAI function calling format.

    If tool_names is None, returns all built-in tools.
    """
    if tool_names is None:
        return [t.to_openai_format() for t in BUILTIN_TOOLS.values()]
    return [
        BUILTIN_TOOLS[name].to_openai_format()
        for name in tool_names if name in BUILTIN_TOOLS
    ]
