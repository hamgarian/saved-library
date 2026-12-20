// Runs inside a signed-in instagram.com tab (Claude in Chrome javascript_tool). Read-only.
// Walks the saved feed, fetches each new post's media, and saves bundles (index + raw media) as downloads
// named igb-<run>-<seq>.bin for `lib.py process` to ingest. Replace the __PLACEHOLDERS__ before running:
//   __RUN__ short id | __SKIP__ JSON array of analysed shortcodes (`lib.py done-codes`) | __PAGES__ feed pages to walk (21 posts each, Infinity = all)
//   __RESUME__ true = continue from the committed bookmark in this site's localStorage, false = start at the newest save
//   __COMMIT__ true = the previous run's bundle was processed by lib.py, so advance the bookmark past it first
//   __FIRST__ skip media for posts before this feed position (0 = none; cheaper than a long SKIP list)
//   __PER_BUNDLE__ posts per bundle | __MAX_MB__ bundle size cap | __PAUSE_MS__ wait after each bundle
// The resume cursor stays in localStorage (keys igh_cursor, igh_pos) so it never has to pass through the assistant.
// Chrome allows one automatic download per TAB unless the user allowed more for instagram.com (a reload does not
// reset it), so keep __PER_BUNDLE__ and __MAX_MB__ high enough that a run is a single bundle
// and use a new tab for every run.
// Control while running: window.__h.pause = true/false, window.__h.stop = true. Progress: window.__h.
window.__h = {run: '__RUN__', done: false, error: null, pause: false, stop: false, pages: 0, seen: 0,
  queued: 0, skipped: 0, bundles: 0, mb: 0, tooLarge: 0, fetchErrors: 0, endOfFeed: false, startPos: 0};
(async () => {
  const s = window.__h, sleep = ms => new Promise(ok => setTimeout(ok, ms)), enc = t => new TextEncoder().encode(t);
  const SKIP = new Set(__SKIP__), PAGES = __PAGES__, RESUME = __RESUME__, PER = __PER_BUNDLE__, MAX_MB = __MAX_MB__, PAUSE = __PAUSE_MS__;
  const H = {headers: {'X-IG-App-ID': '936619743392459'}, credentials: 'include'};
  let items = [], parts = [], off = 0, withMedia = 0;
  // Two-step bookmark: a run writes igh_next*; only a later run started with COMMIT (after lib.py processed the
  // previous bundle) promotes it to igh_cursor. A bundle Chrome failed to save therefore never skips posts.
  if (__COMMIT__ && localStorage.getItem('igh_next')) {
    localStorage.setItem('igh_cursor', localStorage.getItem('igh_next')); localStorage.setItem('igh_pos', localStorage.getItem('igh_next_pos'));
  }
  localStorage.removeItem('igh_next'); localStorage.removeItem('igh_next_pos');
  let maxId = RESUME ? (localStorage.getItem('igh_cursor') || '') : '';
  let pos = RESUME ? Number(localStorage.getItem('igh_pos') || 0) : 0;
  s.startPos = pos;
  if (RESUME && !maxId) { s.error = 'no resume cursor: run once with RESUME false and a SKIP list'; s.done = true; return; }

  const image = iv => { // largest candidate not wider than 1080
    const c = ((iv && iv.candidates) || []).slice().sort((a, b) => b.width - a.width);
    return (c.find(x => x.width <= 1080) || c[c.length - 1] || {}).url;
  };
  const sources = m => {
    if (m.video_versions && m.video_versions.length) {
      const v = m.video_versions.slice().sort((a, b) => a.width * a.height - b.width * b.height)[0];
      return [{url: v.url, mime: 'video/mp4'}];
    }
    // shortcut: carousels send the first 4 slides as still images (a video slide sends its cover), raise if slides matter
    const slides = m.carousel_media ? m.carousel_media.slice(0, 4) : [m];
    return slides.map(x => ({url: image(x.image_versions2), mime: 'image/jpeg'})).filter(x => x.url);
  };
  const flush = async last => {
    if (!items.length && !last) return;
    const idx = enc(JSON.stringify({run: s.run, seq: s.bundles, last, items}));
    const a = document.createElement('a');
    a.href = URL.createObjectURL(new Blob([enc(String(idx.length).padStart(10, '0')), idx, ...parts], {type: 'application/octet-stream'}));
    a.download = 'igb-' + s.run + '-' + String(s.bundles).padStart(4, '0') + '.bin';
    a.click();
    setTimeout(() => URL.revokeObjectURL(a.href), 120000); // free the bundle's memory once Chrome has written it
    s.bundles++; s.lastFlush = new Date().toISOString(); items = []; parts = []; off = 0; withMedia = 0;
    if (!last) { const until = Date.now() + PAUSE; while ((Date.now() < until || s.pause) && !s.stop) await sleep(1000); }
  };

  try {
    while (s.pages < PAGES && !s.stop) {
      const r = await fetch('/api/v1/feed/saved/posts/' + (maxId ? '?max_id=' + encodeURIComponent(maxId) : ''), H);
      if (!r.ok) throw new Error('feed HTTP ' + r.status); // 429 or a checkpoint: stop, never retry in a loop
      const j = await r.json();
      for (const {media: m} of j.items || []) {
        if (!m) continue;
        const reel = m.product_type === 'clips';
        // m.pk is a number above 2^53 and arrives rounded; m.id is the exact "<pk>_<owner>" string
        const rec = {pk: String(m.id || m.pk).split('_')[0], code: m.code, user: m.user && m.user.username,
          type: reel ? 'reel' : m.carousel_media ? 'carousel' : m.media_type === 2 ? 'video' : 'photo',
          caption: m.caption ? m.caption.text : '', posted: new Date(m.taken_at * 1000).toISOString(),
          likes: m.like_count, plays: m.play_count, duration: m.video_duration || null,
          collections: (m.saved_collection_ids || []).map(String), feed_pos: pos++};
        s.seen++;
        if (!SKIP.has(rec.code) && rec.feed_pos >= __FIRST__ && !s.stop) {
          rec.parts = [];
          for (const src of sources(m)) {
            try {
              const vr = await fetch(src.url);
              if (!vr.ok) throw new Error('media HTTP ' + vr.status);
              const b = await vr.blob();
              if (b.size > 45e6) { rec.too_large = true; s.tooLarge++; continue; }
              parts.push(b); rec.parts.push({off, bytes: b.size, mime: src.mime}); off += b.size; s.mb += b.size / 1e6;
            } catch (e) { rec.fetch_error = String(e.message || e); s.fetchErrors++; }
            // No timer here on purpose: Chrome slows timers in a background tab to one per minute after 5 minutes.
            // The media fetch itself paces the loop.
          }
          if (rec.parts.length) { withMedia++; s.queued++; } else delete rec.parts;
        } else s.skipped++;
        items.push(rec);
        if (withMedia >= PER || off >= MAX_MB * 1e6) await flush(false);
        if (s.stop) break;
      }
      s.pages++;
      // a page is only checkpointed once all of it is in a bundle, so a resumed run never skips posts
      if (!j.more_available || !j.next_max_id) { s.endOfFeed = true; break; }
      maxId = j.next_max_id;
      localStorage.setItem('igh_next', maxId); localStorage.setItem('igh_next_pos', String(pos));
      if (!s.queued) await sleep(1500); // only pause between feed pages when nothing was fetched in between (skip-only pages)
    }
    await flush(true);
  } catch (e) {
    s.error = String(e.message || e);
    try { await flush(true); } catch (_) {}
  }
  s.done = true;
})();
'started'
