# Media Analysis Pipeline

The pipeline transforms raw saved posts or videos into structured, searchable JSON entries:

```text
ingest / harvest -> mark-all -> fetch (720p small copies) -> watch (provider) -> vocab -> index -> vectors -> purge
```

## Choosing a provider

Set `SAVED_LIBRARY_PROVIDER` or pass `--provider`:

### 1. `openai_compat` (OpenAI-compatible vision/video endpoint)
Works with LiteLLM, OpenRouter, Ollama/vLLM vision servers, or any local OpenAI-compatible gateway that accepts base64 data URLs inside `image_url` message parts.

```bash
export VISION_API_URL="http://127.0.0.1:8000/v1/chat/completions"
export VISION_API_KEY="your-key"
export VISION_MODELS="gemini/gemini-2.5-flash,openai/gpt-4o-mini"
saved-library-tags update --provider openai_compat
```

### 2. `gemini_api` (Direct official Google Gemini API)
Sends compressed video and audio inline to `generativelanguage.googleapis.com` with JSON output mode.

```bash
export GEMINI_API_KEY="your-gemini-key"
export GEMINI_MODEL="gemini-2.5-flash"
saved-library-tags update --provider gemini_api
```

### 3. `vertex` (Google Cloud Vertex AI)
Uses `gcloud auth print-access-token` against your own GCP project and location.

```bash
export VERTEX_PROJECT="your-gcp-project"
export VERTEX_LOCATION="global"
export VERTEX_MODEL="gemini-2.5-flash"
saved-library-tags update --provider vertex
```

### 4. `agent_cli` (Native video/audio Agent CLIs: Codex, agy, or custom)
Adapts any local CLI that can natively inspect video/audio files (`cwd` is isolated to the media directory, `shell=False`, strict stop-on-refusal guard):

```bash
# Built-in preset example (Codex)
saved-library-tags update --provider agent_cli --cli-preset codex --workers 1

# Built-in preset example (agy)
saved-library-tags update --provider agent_cli --cli-preset agy --workers 1

# Fully custom CLI template
export AGENT_CLI_BIN="my-video-agent"
export AGENT_CLI_CMD='{bin} analyze --file {media_path} --prompt-file {prompt_file}'
saved-library-tags update --provider agent_cli --workers 1
```

Supported template placeholders: `{bin}`, `{model}`, `{media_name}`, `{media_path}`, `{prompt}`, `{prompt_file}`, `{timeout}`.

> **ToS & quota warning:** Only run automated or bulk media analysis through accounts/CLIs whose Terms of Service permit it. Any sign of auth, billing, quota, or rate-limit refusal immediately raises `QuotaExhaustedError` and stops the run with exit code `2`.

### 5. `modal` (Self-hosted open-weights GPU batch pipeline)
Runs Whisper (timestamped speech transcription) + Qwen3-Omni (audio description) + Qwen vision-language analysis on Modal GPUs (`src/saved_library/modal_qwen.py`).

```bash
pip install -e ".[modal]"
export MODAL_PROFILES="my-modal-profile"
export MODAL_GPUS=1
saved-library-tags update --provider modal --model Qwen/Qwen3.8-27B
```

## Multi-source ingestion

```bash
# Local files (referenced in place; never deleted by purge)
saved-library ingest-local ./video1.mp4 ./video2.mov --creator local --caption "Reference reel"

# Remote URLs supported by yt-dlp
saved-library ingest-url https://www.youtube.com/watch?v=VIDEO_ID
```

## Custom providers in Python

```python
from saved_library.providers import ProviderCapabilities, register_provider

class MyProvider:
    name = "my_provider"
    capabilities = ProviderCapabilities(video=True, audio=True, images=True)

    def analyze(self, item, media_path, prompt):
        return {
            "summary": "...",
            "point": "...",
            "timeline": [],
            "steps": [],
            "insights": [],
            "tools": [],
            "tags": {"subject": [], "technique": [], "tool": [], "format": [],
                     "editing": [], "audio": [], "tone": [], "intent": [], "meta": []},
            "_model": "my-model-v1",
        }

register_provider("my_provider", MyProvider)
```
