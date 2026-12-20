"""Centralized, cross-platform configuration resolved from environment variables.

Every function reads the environment at call time (instead of freezing values at import time)
so tests, CLI flags, and multiple MCP instances can point at different databases cleanly.
"""
from __future__ import annotations

import os
import pathlib
import shutil
import sys

PACKAGE_DIR = pathlib.Path(__file__).resolve().parent
WEB_DIR = PACKAGE_DIR / "web"


def _repo_root() -> pathlib.Path | None:
    """Return the source checkout root when running editable / from git, else None."""
    cand = PACKAGE_DIR.parent.parent
    if (cand / "pyproject.toml").is_file():
        return cand
    return None


def data_dir() -> pathlib.Path:
    """Default directory for mutable library state (DB, thumbs, media, sync token)."""
    raw = os.environ.get("SAVED_LIBRARY_DATA_DIR", "").strip()
    if raw:
        return pathlib.Path(raw).expanduser().resolve()
    root = _repo_root()
    if root is not None:
        return root / "data"
    if sys.platform == "win32":
        base = os.environ.get("LOCALAPPDATA") or os.path.expanduser("~\\AppData\\Local")
        return pathlib.Path(base) / "saved-library"
    if sys.platform == "darwin":
        return pathlib.Path.home() / "Library" / "Application Support" / "saved-library"
    xdg = os.environ.get("XDG_DATA_HOME") or str(pathlib.Path.home() / ".local" / "share")
    return pathlib.Path(xdg) / "saved-library"


def db_path() -> pathlib.Path:
    raw = os.environ.get("SAVED_LIBRARY_DB", "").strip()
    if raw:
        return pathlib.Path(raw).expanduser().resolve()
    return data_dir() / "library.db"


def media_dir() -> pathlib.Path:
    """Temporary folder for downloaded small copies used during analysis."""
    raw = (os.environ.get("SAVED_LIBRARY_MEDIA_DIR") or os.environ.get("IG_MEDIA_DIR") or "").strip()
    if raw:
        return pathlib.Path(raw).expanduser().resolve()
    return data_dir() / "media-work"


def cache_dir() -> pathlib.Path:
    """Rolling cache folder for view_reel frame extraction (auto-purged after CACHE_DAYS)."""
    raw = os.environ.get("SAVED_LIBRARY_CACHE_DIR", "").strip()
    if raw:
        return pathlib.Path(raw).expanduser().resolve()
    if sys.platform == "win32":
        base = os.environ.get("LOCALAPPDATA") or os.path.expanduser("~\\AppData\\Local")
        return pathlib.Path(base) / "saved-library" / "cache"
    if sys.platform == "darwin":
        return pathlib.Path.home() / "Library" / "Caches" / "saved-library"
    xdg = os.environ.get("XDG_CACHE_HOME") or str(pathlib.Path.home() / ".cache")
    return pathlib.Path(xdg) / "saved-library"


def vocab_path() -> pathlib.Path:
    raw = os.environ.get("SAVED_LIBRARY_VOCAB", "").strip()
    if raw:
        return pathlib.Path(raw).expanduser().resolve()
    root = _repo_root()
    if root is not None and (root / "config" / "tag-vocabulary.md").is_file():
        return root / "config" / "tag-vocabulary.md"
    return data_dir() / "tag-vocabulary.md"


def browser_dir() -> pathlib.Path:
    root = _repo_root()
    if root is not None:
        return root / "browser"
    return data_dir() / "browser"


def find_mono_font() -> str | None:
    """Locate a monospace font file for FFmpeg drawtext timestamps across OSes."""
    override = os.environ.get("SAVED_LIBRARY_MONO_FONT", "").strip()
    if override:
        p = pathlib.Path(override).expanduser()
        return str(p) if p.is_file() else None
    candidates = [
        # Windows
        r"C:\Windows\Fonts\consola.ttf",
        r"C:\Windows\Fonts\cour.ttf",
        # macOS
        "/System/Library/Fonts/Menlo.ttc",
        "/System/Library/Fonts/Supplemental/Courier New.ttf",
        # Linux
        "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationMono-Regular.ttf",
        "/usr/share/fonts/TTF/DejaVuSansMono.ttf",
    ]
    for c in candidates:
        if os.path.isfile(c):
            return c
    return None


def ytdlp_cookies() -> str:
    return (
        os.environ.get("SAVED_LIBRARY_YTDLP_COOKIES")
        or os.environ.get("IG_YTDLP_COOKIES")
        or ""
    ).strip()


def vision_api_url() -> str:
    return (
        os.environ.get("VISION_API_URL")
        or os.environ.get("OPENAI_BASE_URL")
        or "http://127.0.0.1:8000/v1/chat/completions"
    ).strip()


def vision_api_key() -> str:
    return (os.environ.get("VISION_API_KEY") or os.environ.get("OPENAI_API_KEY") or "").strip()


def vision_models() -> list[str]:
    raw = os.environ.get("VISION_MODELS", "gemini/gemini-2.5-flash,openai/gpt-4o-mini")
    return [m.strip() for m in raw.split(",") if m.strip()]


def gemini_api_key() -> str:
    return os.environ.get("GEMINI_API_KEY", "").strip()


def gemini_model() -> str:
    return os.environ.get("GEMINI_MODEL", "gemini-2.5-flash").strip()


def vertex_project() -> str:
    return os.environ.get("VERTEX_PROJECT", "").strip()


def vertex_location() -> str:
    return os.environ.get("VERTEX_LOCATION", "global").strip()


def vertex_model() -> str:
    return (
        os.environ.get("VERTEX_MODEL")
        or os.environ.get("IG_VERTEX_MODEL")
        or "gemini-2.5-flash"
    ).strip()


def modal_profiles() -> list[str]:
    raw = os.environ.get("MODAL_PROFILES", "").strip()
    return [p.strip() for p in raw.split(",") if p.strip()]


def modal_python() -> str:
    return os.environ.get("MODAL_PYTHON", "").strip() or sys.executable


def agent_cli_preset() -> str:
    return os.environ.get("AGENT_CLI_PRESET", "custom").strip().lower()


def agent_cli_bin() -> str:
    override = os.environ.get("AGENT_CLI_BIN", "").strip()
    if override:
        return override
    preset = agent_cli_preset()
    for name in ([preset] if preset in ("codex", "agy") else ["codex", "agy"]):
        found = shutil.which(name)
        if found:
            return found
    return preset


def agent_cli_model() -> str:
    return (os.environ.get("AGENT_CLI_MODEL") or os.environ.get("AGY_MODEL") or "").strip()


def agent_cli_timeout() -> int:
    try:
        return max(30, int(os.environ.get("AGENT_CLI_TIMEOUT", "600")))
    except ValueError:
        return 600


def embed_model() -> str:
    return os.environ.get(
        "SAVED_LIBRARY_EMBED_MODEL",
        "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2",
    ).strip()


def default_provider() -> str:
    return os.environ.get("SAVED_LIBRARY_PROVIDER", "openai_compat").strip().lower()
