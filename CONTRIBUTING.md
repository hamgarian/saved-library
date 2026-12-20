# Contributing

Contributions are welcome — especially new analyzer providers, media source adapters, tag vocabulary improvements, and cross-platform bug fixes.

## Ground rules

1. **Never commit personal data:** no real databases, media clips, tokens, personal handles, private Instagram shortcodes, or machine-specific paths.
2. **Keep core stdlib-only:** `saved_library.lib` and the core dashboard must run with only Python's standard library. Put optional dependencies under `[project.optional-dependencies]` in `pyproject.toml`.
3. **Preserve safety boundaries:** keep `server` / `post_data` / `fence` separation in MCP responses, keep `127.0.0.1` loopback binding, and avoid `shell=True` in subprocess helpers.
4. **Stop on provider refusal:** custom providers must raise `QuotaExhaustedError` on auth/quota/billing/rate-limit refusals instead of retrying in a loop.

## Local setup & checks

```bash
python -m pip install -e ".[mcp,dev]"
pytest -v
python scripts/privacy_audit.py
```

## Adding a new analyzer provider

1. Create a module under `src/saved_library/providers/` implementing `AnalyzerProvider` (`name`, `capabilities`, `analyze(item, media_path, prompt) -> dict`).
2. Raise `QuotaExhaustedError` on non-recoverable auth/quota/rate-limit errors and `ProviderError` on per-item failures.
3. Register it in `src/saved_library/providers/__init__.py` via `register_provider(...)`.
4. Add unit tests using mocked responses (no live API calls in CI).
