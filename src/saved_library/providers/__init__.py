"""Built-in video/audio analyzer providers and registry helpers."""
from __future__ import annotations

from .agent_cli import AgentCLIProvider
from .base import (
    AnalyzerProvider,
    ProviderCapabilities,
    ProviderError,
    QuotaExhaustedError,
    build_item_prompt,
    get_provider,
    guess_mime,
    list_providers,
    parse_json_reply,
    register_provider,
)
from .gemini_api import GeminiAPIProvider
from .modal_runner import ModalBatchProvider
from .openai_compat import OpenAICompatProvider
from .vertex import VertexProvider

register_provider("openai_compat", OpenAICompatProvider)
register_provider("gemini_api", GeminiAPIProvider)
register_provider("vertex", VertexProvider)
register_provider("agent_cli", AgentCLIProvider)
register_provider("modal", ModalBatchProvider)

__all__ = [
    "AgentCLIProvider",
    "AnalyzerProvider",
    "GeminiAPIProvider",
    "ModalBatchProvider",
    "OpenAICompatProvider",
    "ProviderCapabilities",
    "ProviderError",
    "QuotaExhaustedError",
    "VertexProvider",
    "build_item_prompt",
    "get_provider",
    "guess_mime",
    "list_providers",
    "parse_json_reply",
    "register_provider",
]
