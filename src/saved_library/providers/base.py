"""Pluggable multimodal analyzer provider protocol, registry, and shared JSON parser."""
from __future__ import annotations

import json
import mimetypes
import re
from dataclasses import dataclass
from typing import Any, Callable, Protocol


class ProviderError(RuntimeError):
    """Recoverable error analyzing a single item (bad JSON, transient timeout, etc.)."""


class QuotaExhaustedError(RuntimeError):
    """Non-recoverable refusal / auth / quota / billing / rate-limit error.

    Runners MUST stop immediately instead of retrying in a loop when this is raised.
    """


@dataclass(frozen=True)
class ProviderCapabilities:
    video: bool = True
    audio: bool = True
    images: bool = True
    batch: bool = False
    local_only: bool = False
    notes: str = ""


class AnalyzerProvider(Protocol):
    name: str
    capabilities: ProviderCapabilities

    def analyze(self, item: dict[str, Any], media_path: str, prompt: str) -> dict[str, Any]:
        """Analyze one local media file and return a structured breakdown dict containing at least
        `summary` and `tags` (and optional `_model` / `_usage` metadata)."""


ProviderFactory = Callable[..., AnalyzerProvider]
_REGISTRY: dict[str, ProviderFactory] = {}


def register_provider(name: str, factory: ProviderFactory) -> None:
    _REGISTRY[name.strip().lower()] = factory


def list_providers() -> list[str]:
    return sorted(_REGISTRY)


def get_provider(name: str, **kwargs: Any) -> AnalyzerProvider:
    key = (name or "").strip().lower()
    if key not in _REGISTRY:
        raise ValueError(f"unknown provider {name!r}; available: {', '.join(list_providers())}")
    return _REGISTRY[key](**kwargs)


def guess_mime(path: str) -> str:
    low = path.lower()
    if low.endswith(".mp4") or low.endswith(".m4v"):
        return "video/mp4"
    if low.endswith(".mov"):
        return "video/quicktime"
    if low.endswith(".mkv"):
        return "video/x-matroska"
    if low.endswith(".webm"):
        return "video/webm"
    if low.endswith(".jpg") or low.endswith(".jpeg"):
        return "image/jpeg"
    if low.endswith(".png"):
        return "image/png"
    if low.endswith(".webp"):
        return "image/webp"
    mime, _ = mimetypes.guess_type(path)
    return mime or "application/octet-stream"


def build_item_prompt(base_prompt: str, item: dict[str, Any]) -> str:
    """Append untrusted item context cleanly beneath the task prompt."""
    duration = item.get("duration")
    length = f"Duration: {int(duration)} seconds\n" if duration else ""
    creator = item.get("user") or item.get("creator") or "unknown"
    caption = (item.get("caption") or "")[:800]
    return f"{base_prompt}\n\n{length}Creator: @{creator}\nCaption: {caption}"


def parse_json_reply(raw: str) -> dict[str, Any]:
    """Extract and validate the first JSON object carrying `tags` and `summary`."""
    m = re.search(r"\{.*\}", raw or "", re.S)
    if not m:
        raise ProviderError("no JSON in reply: " + (raw or "").strip()[:120])
    try:
        j = json.loads(m.group(0))
    except ValueError:
        dec = json.JSONDecoder()
        for match in re.finditer(r"\{", raw):
            try:
                cand = dec.raw_decode(raw, match.start())[0]
            except ValueError:
                continue
            if isinstance(cand, dict) and isinstance(cand.get("tags"), dict):
                j = cand
                break
        else:
            raise ProviderError("malformed JSON in reply: " + (raw or "").strip()[:120])
    if not isinstance(j, dict) or not isinstance(j.get("tags"), dict) or not j.get("summary"):
        raise ProviderError("reply missing required 'tags' dict or 'summary' string")
    return j
