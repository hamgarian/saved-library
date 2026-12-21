# Assets

Visual assets for the README and GitHub social preview.

- **Synthetic demo captures** (`dashboard-*.png`, `activity.png`, `social-preview.png`) come exclusively from the 15-item synthetic demo dataset (`saved-library-demo`) with synthetic poster thumbnails.
- **Real craft showcase** (`real-showcase.png`, `demo.gif`, `demo.mp4`) shows only 6 curated public game-dev / VFX / shader reels (`@vasilev.yegor`, `@porsukgames`, `@click.game.hub`, `@patch_gg`, `@jesslwiseman`) alongside aggregate DB counts (`2,377` posts, `1,114` craft, `1,976` creators, `9` tag types) — zero personal notes, collections, save dates, verdicts, or private posts.

| File | Description |
|---|---|
| `logo.svg` | Vector emblem matching the dashboard's Neo-Brutalist palette |
| `social-preview.png` | `1280×640` GitHub social preview / Open Graph card |
| `real-showcase.png` | `1440×880` showcase grid of 6 public craft reels extracted from a real 2,377-post DB |
| `demo.gif` | `720×405` looping preview of the 13s real-UI walkthrough (inline in `README.md`) |
| `demo.mp4` | `1280×720` H.264 30fps 13.2s walkthrough (`+faststart`) rendered natively in EffectCraft 0.26.0 from the real `saved-library serve` Chrome UI + verbatim `saved-library-mcp` stdio output, with 3D DOM-targeted camera bridges, 24-sample native motion blur, and stereo SFX |
| `dashboard-home.png` | Live dashboard browse & filter view (synthetic demo) |
| `dashboard-search.png` | Live `hit stop` search with `Craft only` enabled (synthetic demo) |
| `dashboard-breakdown.png` | Opened breakdown modal (`DEMO0001`: steps, timeline, insights, tools; synthetic demo) |
| `dashboard-charts.png` | Library charts (`useful_for`, `kind`, collections; synthetic demo) |
| `activity.png` | Live `/activity` feed showing notes, tag edit with `Undo`, task log, and verdict (synthetic demo) |

> Set `social-preview.png` as the repository's Social Preview image under **GitHub Settings → General → Social preview**.
