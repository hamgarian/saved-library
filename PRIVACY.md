# Privacy Policy & Data Hygiene

`saved-library` is designed so your personal library stays strictly local on your machine and never leaks into source control.

## What stays local only (gitignored by default)

- `data/` — SQLite database (`library.db`), thumbnails, cached media, `collections.json`, `sync.token`, logs, and rendered userscripts.
- `*.mp4`, `*.mov`, `*.mkv`, `*.webm`, `*.wav`, `*.mp3`, `*.m4a` — downloaded or local media files.
- `browser/saved-library.installed.user.js` and `browser/sync-run.js` — generated scripts that embed your local sync token or known post IDs.
- Model dumps, chat exports, and eval outputs (`qwen*_pilot*.json`, `qwen_*_cache.json`, `chat-export-*.md`, `eval/results*.json`, `eval/self_ab_*`, `eval/taste/`).
- `.env` files and local `.privacy-denylist.txt`.

## External network calls (opt-in only)

- **Demo mode (`saved-library-demo`)**, **FTS5 search**, **dashboard UI**, and **pytest suite** make zero external network calls.
- **Semantic search (`[semantic]`)** downloads the embedding model once from Hugging Face to your local cache, then runs completely offline on CPU.
- **Media fetching / `view_reel`** calls `yt-dlp` or Instagram's public preview URL only for the specific item requested.
- **Video/audio analysis (`saved-library-tags watch/update`)** sends compressed copies only to the provider you explicitly configure (`openai_compat`, `gemini_api`, `vertex`, `agent_cli`, or `modal`).

## Pre-publish audit

Before pushing a fork or derivative repo, run:

```bash
python scripts/privacy_audit.py
# Optional: supply your own local deny-list (gitignored) of usernames, emails, paths, or private IDs
python scripts/privacy_audit.py --denylist .privacy-denylist.txt
```
