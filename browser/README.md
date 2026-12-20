# Browser Sync Scripts

Strictly **read-only** helpers for Instagram's Saved feed. They never save, unsave, like, comment, follow, or reorganize collections, and pause immediately on HTTP `401`, `403`, or `429`.

| File | Purpose |
|---|---|
| [`saved-library.user.js`](saved-library.user.js) | Tampermonkey template (`__PORT__` and `__TOKEN__` placeholders only — never commit rendered output). |
| [`harvest.js`](harvest.js) | One-shot bundle harvester for DevTools console (`igb-<run>-<seq>.bin` downloads). |
| [`console-run.js`](console-run.js) | Companion console runner snippet. |

## Quick setup (Tampermonkey)

```bash
saved-library serve --port 8765
saved-library userscript --port 8765
```

Paste the generated `<data_dir>/saved-library.installed.user.js` (gitignored) into Tampermonkey and save. Full guide: [`../docs/browser-sync.md`](../docs/browser-sync.md).
