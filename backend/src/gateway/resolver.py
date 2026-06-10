"""Provider resolver — lazy-loading registry that breaks circular imports.

All provider adapters register themselves here at *module load time* via the
``_register_provider`` helper.  Downstream code (API layer, engine, etc.)
calls ``get_provider_class`` or ``build_provider`` to obtain a concrete class
or instance without importing any provider module directly.

This eliminates the circular dependency chain that existed when
``src.api.v1.models`` imported every provider class while being imported
( lazily ) by ``src.engine.*`` modules.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from src.utils.exceptions import BadRequestError
from src.utils.logger import get_logger

if TYPE_CHECKING:
    from src.gateway.providers.base import BaseProvider

logger = get_logger(__name__)

# ---------------------------------------------------------------------------
# Internal registry
# ---------------------------------------------------------------------------

_registry: dict[str, str] = {
    # provider_type → fully-qualified module path
    # Populated below via _register_provider calls.
}

_cache: dict[str, type[BaseProvider]] = {}


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def _register_provider(provider_type: str, module_path: str) -> None:
    """Register a provider by its type key and the dotted module path.

    This is called once per provider at the bottom of this file so that the
    mapping lives in a single, well-known place.
    """
    if provider_type in _registry:
        logger.warning(
            "provider_already_registered",
            provider_type=provider_type,
            existing=_registry[provider_type],
            new=module_path,
        )
    _registry[provider_type] = module_path


def get_provider_class(name: str) -> type[BaseProvider]:
    """Return the provider *class* for ``name``, importing it lazily.

    The import happens only on the first access; subsequent calls return the
    cached class directly.
    """
    if name in _cache:
        return _cache[name]

    module_path = _registry.get(name)
    if module_path is None:
        available = ", ".join(sorted(_registry)) or "none"
        raise BadRequestError(
            f"Unsupported provider type: {name}. Registered: {available}"
        )

    # Lazy import — only touches the provider module when actually needed
    import importlib

    module = importlib.import_module(module_path)

    # Convention: the class lives at module top-level and its class attribute
    # ``provider_type`` matches the registered key.
    for attr_name in dir(module):
        attr = getattr(module, attr_name)
        if (
            isinstance(attr, type)
            and hasattr(attr, "provider_type")
            and attr.provider_type == name
        ):
            _cache[name] = attr
            return attr

    raise BadRequestError(
        f"Provider class with provider_type='{name}' not found in {module_path}"
    )


def build_provider(provider_type: str, *, api_key: str | None = None,
                   base_url: str | None = None,
                   config: dict | None = None) -> BaseProvider:
    """Instantiate a provider adapter from its type key and credentials.

    This is the drop-in replacement for the old ``_build_provider(p)`` helper
    that lived in ``src.api.v1.models``.
    """
    cls = get_provider_class(provider_type)
    return cls(api_key=api_key, base_url=base_url, config=config)


def list_registered_providers() -> list[str]:
    """Return sorted list of all registered provider type keys."""
    return sorted(_registry.keys())


# ---------------------------------------------------------------------------
# Registration — single source of truth
# ---------------------------------------------------------------------------

_register_provider("openai",    "src.gateway.providers.openai")
_register_provider("anthropic", "src.gateway.providers.anthropic")
_register_provider("tongyi",    "src.gateway.providers.tongyi")
_register_provider("gemini",    "src.gateway.providers.gemini")
_register_provider("wenxin",    "src.gateway.providers.wenxin")
_register_provider("zhipu",     "src.gateway.providers.zhipu")
_register_provider("deepseek",  "src.gateway.providers.deepseek")
_register_provider("minimax",   "src.gateway.providers.minimax")
