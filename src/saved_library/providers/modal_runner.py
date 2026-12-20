"""Batch GPU runner adapter for self-hosted open-weights analysis on Modal (`modal_qwen.py`)."""
from __future__ import annotations

import os
import pathlib
import subprocess
from typing import Any

from .. import config
from .base import ProviderCapabilities, ProviderError, QuotaExhaustedError

PACKAGE_DIR = pathlib.Path(__file__).resolve().parent.parent


class ModalBatchProvider:
    name = "modal"
    capabilities = ProviderCapabilities(
        video=True,
        audio=True,
        images=True,
        batch=True,
        notes="Batch pipeline using Whisper + Qwen3-Omni + VLM on Modal GPUs (requires .[modal] extra).",
    )

    def __init__(
        self,
        profiles: list[str] | None = None,
        model: str | None = None,
        python_exe: str | None = None,
    ) -> None:
        self.profiles = list(profiles if profiles is not None else config.modal_profiles())
        self.model = (model or os.environ.get("MODAL_MODEL", "Qwen/Qwen3.8-27B")).strip()
        self.python_exe = (python_exe or config.modal_python()).strip()

    def run_batch(self) -> int:
        if not self.profiles:
            raise QuotaExhaustedError(
                "MODAL_PROFILES is empty; pass --modal-profile or set MODAL_PROFILES=<profile>"
            )
        script = PACKAGE_DIR / "modal_qwen.py"
        if not script.is_file():
            raise ProviderError(f"Modal script not found: {script}")
        rc = 1
        for prof in self.profiles:
            env = {**os.environ, "MODAL_PROFILE": prof, "PYTHONIOENCODING": "utf-8"}
            rc = subprocess.run(
                [self.python_exe, "-m", "modal", "run", str(script), "--store", "--model", self.model],
                cwd=str(PACKAGE_DIR),
                env=env,
            ).returncode
            if rc == 0:
                return 0
            print(f"Modal profile {prof!r} exited with {rc}; trying next profile", flush=True)
        return rc

    def analyze(self, item: dict[str, Any], media_path: str, prompt: str) -> dict[str, Any]:
        raise ProviderError("modal provider runs in batch mode via run_batch() / `saved-library-tags update --provider modal`")
