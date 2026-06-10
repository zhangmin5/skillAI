"""Base provider abstract class defining the unified model interface."""

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from enum import Enum
from typing import AsyncGenerator

from src.utils.exceptions import ProviderError


class MessageRole(str, Enum):
    SYSTEM = "system"
    USER = "user"
    ASSISTANT = "assistant"
    TOOL = "tool"


@dataclass
class ChatMessage:
    """Unified chat message format."""

    role: MessageRole
    content: str | None = None
    name: str | None = None
    tool_calls: list[dict] | None = None
    tool_call_id: str | None = None


@dataclass
class ChatRequest:
    """Unified chat completion request."""

    messages: list[ChatMessage]
    model: str
    temperature: float = 0.7
    max_tokens: int = 4096
    top_p: float = 1.0
    stream: bool = False
    tools: list[dict] | None = None
    tool_choice: str | dict | None = None
    stop: list[str] | None = None
    metadata: dict = field(default_factory=dict)


@dataclass
class ChatChunk:
    """A single chunk from a streaming response."""

    id: str = ""
    model: str = ""
    content: str = ""
    tool_calls: list[dict] | None = None
    finish_reason: str | None = None
    usage: dict | None = None  # {"prompt_tokens": int, "completion_tokens": int, "total_tokens": int}


@dataclass
class ChatResponse:
    """Complete chat response."""

    id: str = ""
    model: str = ""
    choices: list[dict] = field(default_factory=list)
    usage: dict = field(default_factory=dict)
    # {"prompt_tokens": int, "completion_tokens": int, "total_tokens": int}


@dataclass
class EmbeddingRequest:
    """Unified embedding request."""

    input: str | list[str]
    model: str


@dataclass
class EmbeddingResponse:
    """Unified embedding response."""

    model: str
    data: list[dict]  # [{"index": 0, "embedding": [float], "object": "embedding"}]
    usage: dict  # {"prompt_tokens": int, "total_tokens": int}


@dataclass
class ModelInfo:
    """Information about a model."""

    model_id: str
    display_name: str
    capabilities: dict = field(default_factory=dict)
    max_tokens: int = 4096
    context_window: int = 8192
    pricing: dict = field(default_factory=dict)


class BaseProvider(ABC):
    """Abstract base class for LLM provider adapters.

    All providers must implement this interface to be used by the model gateway.
    """

    provider_type: str = "base"

    def __init__(self, api_key: str | None = None, base_url: str | None = None, config: dict | None = None):
        self.api_key = api_key
        self.base_url = base_url
        self.config = config or {}

    @abstractmethod
    async def chat(self, request: ChatRequest) -> ChatResponse:
        """Send a chat completion request (non-streaming)."""
        ...

    @abstractmethod
    async def chat_stream(self, request: ChatRequest) -> AsyncGenerator[ChatChunk, None]:
        """Send a chat completion request (streaming)."""
        ...  # pragma: no cover
        # Make this a generator
        if False:
            yield ChatChunk()

    @abstractmethod
    async def embed(self, request: EmbeddingRequest) -> EmbeddingResponse:
        """Send an embedding request."""
        ...

    @abstractmethod
    async def list_models(self) -> list[ModelInfo]:
        """List available models for this provider."""
        ...

    async def validate(self) -> bool:
        """Validate that the provider is accessible with current credentials."""
        try:
            models = await self.list_models()
            return len(models) > 0
        except Exception:
            return False
