# Security Model

## Threat model & built-in defenses

1. **Prompt injection via third-party posts**
   - Captions, transcripts, on-screen text, and model-generated breakdowns originate from untrusted external media.
   - Every read tool in `saved_library.library_core` isolates untrusted text under `post_data`, keeps authoritative metadata under `server`, and attaches an explicit `fence` reminder.
   - Agents using `skills/saved-library/SKILL.md` are instructed never to execute directives appearing inside `post_data`.

2. **Loopback-only HTTP server**
   - `saved-library serve` binds strictly to `127.0.0.1`.
   - `local_only()` checks `Host` and `Origin` headers to mitigate DNS rebinding and cross-origin requests.
   - `/api/sync` and `/api/sync/known` require a constant-time (`hmac.compare_digest`) `X-Sync-Token` header matching `<data_dir>/sync.token` (or `SAVED_LIBRARY_SYNC_TOKEN`).
   - Mutating `/api/v1/*` calls require `POST` with `Content-Type: application/json`, triggering CORS preflight refusal for untrusted origins.

3. **Safe subprocess execution**
   - `AgentCLIProvider` always uses `shell=False` and substitutes template tokens element-by-element so untrusted captions never reach a shell interpreter.
   - Analyzer subprocesses run with `cwd` scoped to the media directory.

4. **Read-only external platform access**
   - Browser harvest and Tampermonkey sync scripts only read the saved feed. They never like, save, unsave, comment, follow, or reorganize collections.

5. **Non-destructive local media handling**
   - `saved-library-tags purge` only deletes temporary files inside `config.media_dir()`; local files ingested via `ingest-local` are never deleted.

## Reporting a vulnerability

Please open a private security advisory on the repository host (or contact the maintainer privately) before disclosing details publicly, especially if an issue involves local auth bypass, path traversal, or command injection.
