# Architecture

`saved-library` separates **source-of-truth storage**, **pluggable ingestion & analysis**, **derived search indexes**, and **agent-facing interfaces**.

## High-level flow

```mermaid
flowchart TD
  subgraph Sources["1. Ingestion (multi-source)"]
    S1["Browser sync\n(Instagram saved feed)"]
    S2["saved-library ingest-url\n(YouTube, TikTok, generic URL)"]
    S3["saved-library ingest-local\n(local video/image files)"]
    S4["saved-library-demo\n(synthetic sample-items.json)"]
  end

  subgraph Store["2. Source-of-truth SQLite tables"]
    POSTS["posts\n(metadata, caption, transcript, collections)"]
    WATCH["watch\n(per-item JSON breakdown, tags_raw, state)"]
  end

  subgraph Analysis["3. Pluggable Analyzer Providers"]
    P1["openai_compat"]
    P2["gemini_api"]
    P3["vertex"]
    P4["agent_cli (codex / agy / custom)"]
    P5["modal (Whisper + Qwen3-Omni + VLM)"]
  end

  subgraph Index["4. Derived Search & Agent Logs"]
    ITEMS["items + item_tags + items_fts\n(rebuilt by build_index)"]
    VECS["item_vectors\n(optional fastembed float32 blobs)"]
    LOGS["notes, tag_changes, vocab_changes,\npilots, ratings, task_log, taste"]
  end

  subgraph Surface["5. User & Agent Surfaces"]
    MCP["saved-library-mcp\n(stdio, 15 tools)"]
    HTTP["saved-library serve\n(127.0.0.1 dashboard + /api/v1/*)"]
    SKILL["skills/saved-library/SKILL.md"]
  end

  Sources --> POSTS
  POSTS --> Analysis
  Analysis --> WATCH
  POSTS --> ITEMS
  WATCH --> ITEMS
  ITEMS --> VECS
  ITEMS --> MCP
  VECS --> MCP
  LOGS --> MCP
  ITEMS --> HTTP
  MCP --> SKILL
```

## Key design choices

- **Source-of-truth vs derived tables:** `posts` and `watch` remain authoritative. `build_index()` rebuilds `items`, `item_tags`, and `items_fts` in seconds while preserving `notes`, `tag_changes`, `vocab_changes`, `pilots`, `ratings`, `taste`, and `task_log`.
- **Overlay edits instead of mutating raw model output:** Agent tag fixes (`tag_changes`) and vocabulary overrides (`vocab_changes`) are applied on top of `tags_raw`, making every change auditable and undoable (`undo('tag:N')`, `undo('vocab:N')`).
- **Multi-source IDs without schema breakage:** Item IDs follow `<source>:<source_id>` (`reel:DEMO0001`, `youtube:VIDEOID`, `video:a1b2c3d4e5f6`, `url:9f8e7d6c5b4a`). Legacy Instagram-only SQLite databases automatically resolve rows without a prefix to `reel`.
- **Graceful optional dependencies:** `fastembed` + `numpy` enable hybrid lexical + semantic search via Reciprocal Rank Fusion (`1 / (60 + rank)`). When omitted, `search()` seamlessly falls back to FTS5 + tag ranking and reports `semantic_enabled: false` in `library_overview()`.
- **Runtime configuration (`config.py`):** Paths (`SAVED_LIBRARY_DB`, `SAVED_LIBRARY_DATA_DIR`, `SAVED_LIBRARY_MEDIA_DIR`, `SAVED_LIBRARY_CACHE_DIR`, `SAVED_LIBRARY_VOCAB`) and provider settings are read at call time from environment variables for clean cross-platform operation and test isolation.
