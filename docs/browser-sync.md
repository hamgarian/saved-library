# Browser Sync (Read-Only Instagram Saved Feed)

All browser scripts in `browser/` are strictly **read-only** against Instagram: they only fetch `/api/v1/feed/saved/posts/` using your active signed-in session and never save, unsave, like, comment, follow, or reorganize collections.

## Option A: Automatic Tampermonkey userscript

1. Start the local loopback server:
   ```bash
   saved-library serve --port 8765
   ```
2. Render a private copy containing your generated sync token (stored inside gitignored `<data_dir>/`):
   ```bash
   saved-library userscript --port 8765
   ```
3. In Tampermonkey, create a new script, paste the contents of the generated `saved-library.installed.user.js`, and save.
4. Keep an `instagram.com` tab open: the script checks for new saves on load, after save clicks, and every 10 minutes, sending metadata to `http://127.0.0.1:8765/api/sync` with your `X-Sync-Token` header.

> **Never commit `saved-library.installed.user.js` or `sync.token`.** Both are gitignored.

## Option B: One-shot DevTools console harvest

1. Generate a bundle script with your current skip list:
   ```bash
   saved-library sync-script
   ```
2. Paste `<data_dir>/sync-run.js` into the DevTools console of a signed-in `instagram.com` tab.
3. Monitor `window.__h` until `window.__h.done === true`. It downloads `igb-<run>-<seq>.bin` bundles to your Downloads folder.
4. Ingest metadata (no external API needed):
   ```bash
   saved-library process --meta-only --once
   ```
5. Analyze the new items with your chosen provider:
   ```bash
   saved-library-tags update --provider gemini_api
   ```

## Importing exact save dates

Instagram's live saved-feed API does not expose when a post was saved. Request your official Instagram data export (`saved_posts.json` or `.zip`) and run:

```bash
saved-library import-saves path/to/instagram-export.zip
```
