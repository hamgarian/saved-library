"""OpenAI-compatible multimodal endpoint provider (LiteLLM, OpenRouter, vLLM, Ollama, local gateways)."""
from __future__ import annotations

import base64
import json
import os
import urllib.error
import urllib.request
from typing import Any

from .. import config
from .base import (
    ProviderCapabilities,
    ProviderError,
    QuotaExhaustedError,
    build_item_prompt,
    guess_mime,
    parse_json_reply,
)


class OpenAICompatProvider:
    name = "openai_compat"
    capabilities = ProviderCapabilities(
        video=True,
        audio=True,
        images=True,
        batch=False,
        notes="Sends media as base64 data URLs inside image_url parts (works with OpenAI-compatible vision/video gateways).",
    )

    def __init__(
        self,
        api_url: str | None = None,
        api_key: str | None = None,
        models: list[str] | None = None,
        timeout: int | None = None,
        max_tokens: int = 8000,
    ) -> None:
        self.api_url = (api_url or config.vision_api_url()).strip()
        self.api_key = (api_key if api_key is not None else config.vision_api_key()).strip()
        self.models = list(models or config.vision_models())
        self.timeout = int(timeout or os.environ.get("VISION_API_TIMEOUT", "300"))
        self.max_tokens = max_tokens
        self._dead: set[str] = set()

    def analyze(self, item: dict[str, Any], media_path: str, prompt: str) -> dict[str, Any]:
        if not self.api_key:
            raise QuotaExhaustedError("VISION_API_KEY (or OPENAI_API_KEY) is not set")
        if not self.models:
            raise QuotaExhaustedError("VISION_MODELS is empty")
        with open(media_path, "rb") as fh:
            b64 = base64.b64encode(fh.read()).decode("ascii")
        mime = guess_mime(media_path)
        text = build_item_prompt(prompt, item)
        content = [
            {"type": "text", "text": text},
            {"type": "image_url", "image_url": {"url": f"data:{mime};base64,{b64}"}},
        ]
        for model in self.models:
            if model in self._dead:
                continue
            body = json.dumps({
                "model": model,
                "stream": False,
                "max_tokens": self.max_tokens,
                "messages": [{"role": "user", "content": content}],
            }).encode("utf-8")
            req = urllib.request.Request(
                self.api_url,
                data=body,
                headers={"Authorization": f"Bearer {self.api_key}", "Content-Type": "application/json"},
            )
            try:
                with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                    payload = json.load(resp)
                    out = payload["choices"][0]["message"].get("content") or ""
            except urllib.error.HTTPError as e:
                if e.code in (401, 403):
                    raise QuotaExhaustedError(f"{self.name} HTTP {e.code} for {model}") from e
                if e.code in (429, 503):
                    self._dead.add(model)
                    continue
                raise ProviderError(f"{self.name} HTTP {e.code}: {e.reason}") from e
            except (urllib.error.URLError, TimeoutError, ConnectionError) as e:
                raise ProviderError(f"{self.name} unreachable: {e}") from e
            if not out.strip():
                raise ProviderError("empty reply from endpoint")
            result = parse_json_reply(out)
            result["_model"] = model
            return result
        raise QuotaExhaustedError(f"all configured models exhausted for {self.name}")
