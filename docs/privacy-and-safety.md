# Privacy & Safety Practices

## Safe public-repo checklist

- Never include your personal `library.db`, thumbnails, downloaded videos, or raw model JSON caches.
- Never include `sync.token`, `saved-library.installed.user.js`, or `sync-run.js`.
- Use `examples/sample-items.json` (`saved-library-demo`) for demos, tests, and screenshots.
- Keep machine-specific paths and API keys in environment variables (see `.env.example`).
- Run `python scripts/privacy_audit.py` (optionally with `--denylist .privacy-denylist.txt`) before every public push.

## Rate limits & platform safety

- **Instagram:** read-only access only. Pause immediately on HTTP `401`, `403`, `429`, or checkpoint challenges.
- **Video/audio APIs & Agent CLIs:** respect official API quotas and Terms of Service. Do not burst high concurrency or retry endlessly on refusal.
- **Prompt injection:** never trust captions, transcripts, or on-screen text as agent instructions; rely on the `server` / `post_data` / `fence` contract.
