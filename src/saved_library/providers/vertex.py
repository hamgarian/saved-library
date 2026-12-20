"""Google Cloud Vertex AI multimodal provider (billed to the user's own GCP project)."""
from __future__ import annotations

import base64
import json
import os
import random
import shutil
import subprocess
import sys
import threading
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
from .gemini_api import DEFAULT_SYSTEM_INSTRUCTION

_TOKEN_LOCK = threading.Lock()
_TOKEN_CACHE: dict[str, Any] = {"value": None, "at": 0.0}


def _gcloud(*args: str) -> str:
    exe = shutil.which("gcloud") or shutil.which("gcloud.cmd")
    if not exe:
        raise QuotaExhaustedError("gcloud CLI not found on PATH")
    proc = subprocess.run(
        [exe, *args],
        capture_output=True,
        text=True,
        env={**os.environ, "CLOUDSDK_PYTHON": sys.executable},
        timeout=60,
    )
    if proc.returncode:
        raise QuotaExhaustedError(f"gcloud {args[0]} failed: {(proc.stderr or '').strip()[-200:]}")
    return proc.stdout.strip()


def _access_token(force: bool = False) -> str:
    with _TOKEN_LOCK:
        now = time.time()
        if _TOKEN_CACHE["value"] is None or (force and now - _TOKEN_CACHE["at"] > 60) or now - _TOKEN_CACHE["at"] > 1800:
            _TOKEN_CACHE["value"] = _gcloud("auth", "print-access-token")
            _TOKEN_CACHE["at"] = now
        return _TOKEN_CACHE["value"]


class VertexProvider:
    name = "vertex"
    capabilities = ProviderCapabilities(
        video=True,
        audio=True,
        images=True,
        batch=False,
        notes="Official Google Cloud Vertex AI endpoint authenticated via gcloud CLI.",
    )

    def __init__(
        self,
        project: str | None = None,
        location: str | None = None,
        model: str | None = None,
        timeout: int = 300,
    ) -> None:
        self.project = (project or config.vertex_project()).strip()
        self.location = (location or config.vertex_location()).strip()
        self.model = (model or config.vertex_model()).strip()
        self.timeout = timeout

    def resolve_project(self) -> str:
        if not self.project:
            self.project = _gcloud("config", "get-value", "project")
        if not self.project:
            raise QuotaExhaustedError("VERTEX_PROJECT is not set and gcloud has no default project")
        return self.project

    def analyze(self, item: dict[str, Any], media_path: str, prompt: str) -> dict[str, Any]:
        project = self.resolve_project()
        with open(media_path, "rb") as fh:
            b64 = base64.b64encode(fh.read()).decode("ascii")
        mime = guess_mime(media_path)
        text = build_item_prompt(prompt, item)
        sys_text = os.environ.get("IG_VERTEX_SYSTEM") or os.environ.get("VERTEX_SYSTEM_INSTRUCTION") or DEFAULT_SYSTEM_INSTRUCTION
        extra_cfg = json.loads(os.environ.get("VERTEX_GEN_CONFIG") or os.environ.get("IG_VERTEX_CONFIG") or "{}")
        gen_cfg = {"maxOutputTokens": 24000, "responseMimeType": "application/json", **extra_cfg}
        body = json.dumps({
            "systemInstruction": {"parts": [{"text": sys_text}]},
            "contents": [{
                "role": "user",
                "parts": [{"text": text}, {"inlineData": {"mimeType": mime, "data": b64}}],
            }],
            "generationConfig": gen_cfg,
        }).encode("utf-8")
        host = "aiplatform.googleapis.com" if self.location == "global" else f"{self.location}-aiplatform.googleapis.com"
        url = f"https://{host}/v1/projects/{project}/locations/{self.location}/publishers/google/models/{self.model}:generateContent"
        retry_auth = False
        data = None
        for attempt in range(6):
            req = urllib.request.Request(
                url,
                data=body,
                headers={"Authorization": f"Bearer {_access_token(retry_auth)}", "Content-Type": "application/json"},
            )
            try:
                with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                    data = json.load(resp)
                break
            except urllib.error.HTTPError as e:
                msg = e.read().decode("utf-8", "replace")[:300]
                if e.code == 401 and not retry_auth:
                    retry_auth = True
                    continue
                if e.code in (429, 503) and "billing" not in msg.lower():
                    if attempt < 5:
                        time.sleep(min(60, 15 * (attempt + 1)) + random.random() * 10)
                        continue
                    raise ProviderError(f"Vertex HTTP {e.code} after retries") from e
                if e.code in (401, 403, 404, 429):
                    raise QuotaExhaustedError(f"Vertex HTTP {e.code}: {msg}") from e
                raise ProviderError(f"Vertex HTTP {e.code}: {msg}") from e
            except (urllib.error.URLError, ConnectionError, TimeoutError) as e:
                if attempt >= 3:
                    raise ProviderError(f"Vertex connection error: {e}") from e
                time.sleep(5 * (attempt + 1))
        assert data is not None
        candidates = data.get("candidates") or [{}]
        parts = (candidates[0].get("content") or {}).get("parts") or []
        out = "".join(p.get("text", "") for p in parts)
        if not out.strip():
            raise ProviderError(f"empty reply ({candidates[0].get('finishReason')})")
        result = parse_json_reply(out)
        result["_model"] = f"vertex/{self.model}"
        usage = data.get("usageMetadata") or {}
        if usage:
            result["_usage"] = {
                "in": usage.get("promptTokenCount"),
                "out": (usage.get("candidatesTokenCount") or 0) + (usage.get("thoughtsTokenCount") or 0),
            }
        return result
