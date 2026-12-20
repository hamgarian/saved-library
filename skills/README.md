# Skills

This folder contains the portable Agent Skill for `saved-library`.

## Included skill

- [`saved-library/SKILL.md`](saved-library/SKILL.md) — MCP-first search, inspection, frame checking, curation, note/tag write-back, ingestion, and safety rules.

## Install

Copy `skills/saved-library/` into your agent's skills directory (or let your agent install it from the root README prompt):

| Agent / Host | Typical destination |
|---|---|
| Claude Code | `~/.claude/skills/saved-library/` |
| Codex / generic `.agents` | `~/.agents/skills/saved-library/` or `<project>/.agents/skills/saved-library/` |
| Antigravity | `~/.gemini/config/skills/saved-library/` |
| Project-local | `<project>/.claude/skills/saved-library/` |

Make sure `saved-library-mcp` is also registered in your MCP config (see [`../examples/`](../examples/README.md)).
