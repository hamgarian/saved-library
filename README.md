# saved-library

A local-first, searchable knowledge base for saved videos and posts (Instagram Reels, YouTube, TikTok, local video files, or any `yt-dlp`-compatible URL). Every item is analyzed into a structured, timed breakdown (shot-by-shot timeline, exact tutorial steps, insights, tools, and typed booru-style tags) and exposed to AI agents via an **MCP server**, a **portable Agent Skill**, a **loopback HTTP API**, and a **local web dashboard**.

- **Zero personal data included:** ships with a synthetic 15-item demo dataset (`saved-library-demo`) so you can try everything immediately.
- **Stdlib-only core:** CLI, SQLite + FTS5 search, and web dashboard require no third-party Python packages.
- **Extensible analyzer backends:** plug in any OpenAI-compatible vision/video endpoint, direct Google Gemini API, Vertex AI, self-hosted Modal GPU pipeline (Whisper + Qwen3-Omni + VLM), or native video/audio Agent CLIs (`codex`, `agy`, or any custom command template).
- **Multi-source IDs:** `reel:<shortcode>`, `youtube:<id>`, `tiktok:<id>`, `video:<hash>`, `url:<hash>`.
- **Prompt-injection aware:** every MCP response separates trusted `server` facts from untrusted `post_data` with an explicit `fence`.

---

## Quickstart (Demo Library in 3 Commands)

```bash
git clone <your-repo-url> saved-library
cd saved-library
python -m pip install -e ".[mcp,dev]"

# 1. Seed a fictional 15-item demo library (no personal data or API keys needed)
saved-library-demo --db ./data/demo.db

# 2. Launch the local dashboard (http://127.0.0.1:8765)
SAVED_LIBRARY_DB=./data/demo.db saved-library serve --port 8765

# 3. Or run the stdio MCP server for Claude Code / Desktop / Codex
SAVED_LIBRARY_DB=./data/demo.db saved-library-mcp
```

Optional extras:

```bash
pip install -e ".[semantic]"   # hybrid FTS5 + multilingual vector search (fastembed + numpy)
pip install -e ".[modal]"      # self-hosted Modal GPU pipeline
pip install -e ".[sense]"      # optional visual/audio measurement tools (opencv + pillow)
pip install -e ".[all]"        # mcp + semantic + sense + dev
```

Optional system tools: `ffmpeg` / `ffprobe` (timestamped frame sheets in `view_reel`, duration probing, video transcoding) and `yt-dlp` (fetching remote videos).

---

## Architecture Overview

```mermaid
flowchart LR
  IG["Instagram Saved\n(read-only browser sync)"] --> DB[(SQLite library.db)]
  YT["YouTube / TikTok / URLs\n(ingest-url)"] --> DB
  LOC["Local Video/Image Files\n(ingest-local)"] --> DB
  DEMO["Synthetic Demo\n(saved-library-demo)"] --> DB

  DB --> TAGS["saved-library-tags\n(fetch → analyze → vocab)"]
  TAGS --> P1["openai_compat\n(LiteLLM / OpenRouter / vLLM)"]
  TAGS --> P2["gemini_api / vertex"]
  TAGS --> P3["agent_cli\n(codex / agy / custom CLI)"]
  TAGS --> P4["modal\n(Whisper + Qwen3-Omni + VLM)"]
  TAGS --> DB

  DB --> CORE["library_core\n(FTS5 + optional vectors)"]
  CORE --> MCP["saved-library-mcp\n(15 tools over stdio)"]
  CORE --> HTTP["Dashboard & HTTP API\n(127.0.0.1:8765)"]
  MCP --> AGENT["AI Agents + SKILL.md"]
```

See [docs/architecture.md](docs/architecture.md) for full details.

---

## MCP Server (15 Tools)

Register `saved-library-mcp` in your MCP client (ready-to-copy snippets live in [`examples/`](examples/)):

- **Read tools (9):** `library_overview`, `search`, `get_item`, `browse_tags`, `similar`, `technique_material`, `creator`, `view_reel`, `notes`
- **Write tools (6, logged & undoable where applicable):** `add_note`, `edit_tags`, `edit_vocabulary`, `undo`, `record_verdict`, `log_task`

Full parameter reference and response envelopes: [docs/mcp-tools.md](docs/mcp-tools.md).

### Agent Skill

Copy [`skills/saved-library/SKILL.md`](skills/saved-library/SKILL.md) into your agent host's skills directory (for example `~/.claude/skills/saved-library/SKILL.md` or your project's `.agents/skills/`).

---

## Pluggable Video/Audio Analyzers

Switch providers anytime with `--provider` or `SAVED_LIBRARY_PROVIDER`:

| Provider | What it connects to | Required env vars |
|---|---|---|
| `openai_compat` | Any OpenAI-compatible multimodal endpoint (LiteLLM, OpenRouter, Ollama, vLLM, gateway) | `VISION_API_URL`, `VISION_API_KEY`, `VISION_MODELS` |
| `gemini_api` | Direct Google Gemini REST API (inline video + audio) | `GEMINI_API_KEY`, `GEMINI_MODEL` |
| `vertex` | Google Cloud Vertex AI (`gcloud` auth) | `VERTEX_PROJECT`, `VERTEX_LOCATION`, `VERTEX_MODEL` |
| `agent_cli` | Native video/audio Agent CLIs (`codex`, `agy`, or custom `AGENT_CLI_CMD` template) | `AGENT_CLI_PRESET`, `AGENT_CLI_BIN`, `AGENT_CLI_MODEL` |
| `modal` | Self-hosted open-weights GPU batch pipeline (`src/saved_library/modal_qwen.py`) | `MODAL_PROFILES`, `MODAL_PYTHON` |

Register your own custom Python provider with `saved_library.providers.register_provider("my_provider", MyProvider)`.

> **Important:** Check each provider's Terms of Service and rate limits before running bulk jobs. Every runner stops immediately on auth, quota, billing, or rate-limit refusals instead of retrying in a loop.

---

## Multi-Source Ingestion

```bash
# Local video or image files (referenced in place; never deleted by purge)
saved-library ingest-local ./clips/grade_ref.mp4 --creator local --caption "Split toning test"

# Remote URLs (YouTube, TikTok, Instagram, or generic yt-dlp URLs)
saved-library ingest-url https://www.youtube.com/watch?v=VIDEO_ID

# Analyze all pending items
saved-library-tags update --provider gemini_api

# Inspect registered providers
saved-library-tags providers
```

For read-only Instagram saved-feed harvesting and Tampermonkey sync, see [docs/browser-sync.md](docs/browser-sync.md).

---

## Optional Modules

- **`sense/`** (`pip install -e ".[sense]"`): motion/easing measurement (`sense.measure`), clip rating set builder (`sense.rating_set`), blind judge packing & calibration (`sense.judge`, `sense.calibrate`), and editing-profile ranges (`sense.tastebook`). No personal clips or creator lists are bundled.
- **`eval/`**: automated coverage-verdict benchmark (`eval/coverage_test.py`) and generic MCP eval harness (`eval/run_eval.py` + `eval/library_eval.example.json`).

---

## Repository Layout

```text
src/saved_library/   Core package (config, sources, providers, lib, library_core, library_mcp, tags, modal_qwen, demo, web/)
browser/             Read-only browser harvest & Tampermonkey sync template
config/              Starter typed tag vocabulary (tag-vocabulary.md)
skills/saved-library Portable public Agent Skill (SKILL.md)
examples/            Synthetic 15-item demo JSON + MCP client configs
sense/               Optional visual/audio measurement & tastebook tools
eval/                Coverage test & generic MCP evaluation harness
docs/                Architecture, MCP reference, pipeline, browser sync, vocabulary, privacy & safety
scripts/             Automated privacy/secret audit scanner (privacy_audit.py)
tests/               Pytest suite (unit, integration, HTTP auth, MCP contract, privacy gate)
```

---

## Development & Verification

```bash
pytest -v
python scripts/privacy_audit.py
```

See [PRIVACY.md](PRIVACY.md), [SECURITY.md](SECURITY.md), and [CONTRIBUTING.md](CONTRIBUTING.md).

## License

MIT — Copyright (c) 2026 Hamgarian. See [LICENSE](LICENSE).
