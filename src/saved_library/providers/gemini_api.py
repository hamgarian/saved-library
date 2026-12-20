"""Direct Google Gemini REST API provider (video + audio + images inline, no proxy required)."""
from __future__ import annotations

import base64
import json
import os
import random
import time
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

DEFAULT_SYSTEM_INSTRUCTION = (
    "You are a meticulous video archivist. Thoroughness matters more than brevity: the reader cannot watch the video, "
    "so anything you leave out is lost. Work in three passes before writing JSON. "
    "Pass 1: inspect second by second and note every shot change, line of on-screen text, spoken sentence, and sound cue. "
    "Pass 2: write the timeline from those notes, starting a new entry at each cut or text change. "
    "Pass 3: tag thoroughly across every tag type with specific tags and their general parents. Never invent unsupported tools."
)


class GeminiAPIProvider:
    name = "gemini_api"
    capabilities = ProviderCapabilities(
        video=True,
        audio=True,
        images=True,
        batch=False,
        notes="Official generativelanguage.googleapis.com REST API using GEMINI_API_KEY; sends video/audio inline.",
    )

    def __init__(
        self,
        api_key: str | None = None,
        model: str | None = None,
        system_instruction: str | None = None,
        timeout: int = 300,
        max_output_tokens: int = 24000,
    ) -> None:
        self.api_key = (api_key if api_key is not None else config.gemini_api_key()).strip()
        self.model = (model or config.gemini_model()).strip()
        self.system_instruction = (
            system_instruction
            if system_instruction is not None
            else os.environ.get("GEMINI_SYSTEM_INSTRUCTION", DEFAULT_SYSTEM_INSTRUCTION)
        )
        self.timeout = timeout
        self.max_output_tokens = max_output_tokens

    def analyze(self, item: dict[str, Any], media_path: str, prompt: str) -> dict[str, Any]:
        if not self.api_key:
            raise QuotaExhaustedError("GEMINI_API_KEY is not set")
        with open(media_path, "rb") as fh:
            b64 = base64.b64encode(fh.read()).decode("ascii")
        mime = guess_mime(media_path)
        text = build_item_prompt(prompt, item)
        gen_cfg: dict[str, Any] = {
            "maxOutputTokens": self.max_output_tokens,
            "responseMimeType": "application/json",
        }
        extra = os.environ.get("GEMINI_GEN_CONFIG", "").strip()
        if extra:
            gen_cfg.update(json.loads(extra))
        body = json.dumps({
            "systemInstruction": {"parts": [{"text": self.system_instruction}]},
            "contents": [{
                "role": "user",
                "parts": [
                    {"text": text},
                    {"inlineData": {"mimeType": mime, "data": b64}},
                ],
            }],
            "generationConfig": gen_cfg,
        }).encode("utf-8")
        url = (
            f"https://generativelanguage.googleapis.com/v1beta/models/{self.model}:generateContent"
            f"?key={self.api_key}"
        )
        data = None
        for attempt in range(4):
            req = urllib.request.Request(url, data=body, headers={"Content-Type": "application/json"})
            try:
                with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                    data = json.load(resp)
                break
            except urllib.error.HTTPError as e:
                msg = e.read().decode("utf-8", "replace")[:300]
                if e.code in (401, 403, 404) or (e.code == 429 and "quota" in msg.lower()):
                    raise QuotaExhaustedError(f"Gemini API HTTP {e.code}: {msg}") from e
                if e.code in (429, 503) and attempt < 3:
                    time.sleep(min(60, 10 * (attempt + 1)) + random.random() * 5)
                    continue
                raise ProviderError(f"Gemini API HTTP {e.code}: {msg}") from e
            except (urllib.error.URLError, ConnectionError, TimeoutError) as e:
                if attempt >= 2:
                    raise ProviderError(f"Gemini API connection error: {e}") from e
                time.sleep(4 * (attempt + 1))
        assert data is not None
        candidates = data.get("candidates") or [{}]
        parts = (candidates[0].get("content") or {}).get("parts") or []
        out = "".join(p.get("text", "") for p in parts)
        if not out.strip():
            raise ProviderError(f"empty reply ({candidates[0].get('finishReason')})")
        result = parse_json_reply(out)
        result["_model"] = f"gemini_api/{self.model}"
        usage = data.get("usageMetadata") or {}
        if usage:
            result["_usage"] = {
                "in": usage.get("promptTokenCount"),
                "out": (usage.get("candidatesTokenCount") or 0) + (usage.get("thoughtsTokenCount") or 0),
            }
        return result
