// Paste this whole file into the DevTools console (F12 > Console) of a normal instagram.com tab you opened yourself.
// It continues the harvest from post 589. Keep that tab open; progress: type __h in the console. Stop: __h.stop = true
// If you rerun it later, change FIRST to the "fetched from Instagram" number on the dashboard.
window.__h = {run: 'u' + Date.now().toString(36), done: false, error: null, pause: false, stop: false, pages: 0, seen: 0,
  queued: 0, skipped: 0, bundles: 0, mb: 0, tooLarge: 0, fetchErrors: 0, endOfFeed: false, startPos: 0};
(async () => {
  const s = window.__h, sleep = ms => new Promise(ok => setTimeout(ok, ms)), enc = t => new TextEncoder().encode(t);
  const FIRST = 589, PER = 40, MAX_MB = 250, PAUSE = 45000;
  const H = {headers: {'X-IG-App-ID': '936619743392459'}, credentials: 'include'};
  let items = [], parts = [], off = 0, withMedia = 0;
  if (localStorage.getItem('igh_next')) {
    localStorage.setItem('igh_cursor', localStorage.getItem('igh_next')); localStorage.setItem('igh_pos', localStorage.getItem('igh_next_pos'));
  }
  let maxId = localStorage.getItem('igh_cursor') || '', pos = maxId ? Number(localStorage.getItem('igh_pos') || 0) : 0;
  s.startPos = pos;
  const image = iv => {
    const c = ((iv && iv.candidates) || []).slice().sort((a, b) => b.width - a.width);
    return (c.find(x => x.width <= 1080) || c[c.length - 1] || {}).url;
  };
  const sources = m => {
    if (m.video_versions && m.video_versions.length) {
      const v = m.video_versions.slice().sort((a, b) => a.width * a.height - b.width * b.height)[0];
      return [{url: v.url, mime: 'video/mp4'}];
    }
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
    setTimeout(() => URL.revokeObjectURL(a.href), 120000);
    s.bundles++; items = []; parts = []; off = 0; withMedia = 0;
    if (!last) { const until = Date.now() + PAUSE; while ((Date.now() < until || s.pause) && !s.stop) await sleep(1000); }
  };
  try {
    while (!s.stop) {
      const r = await fetch('/api/v1/feed/saved/posts/' + (maxId ? '?max_id=' + encodeURIComponent(maxId) : ''), H);
      if (!r.ok) throw new Error('feed HTTP ' + r.status);
      const j = await r.json();
      for (const {media: m} of j.items || []) {
        if (!m) continue;
        const reel = m.product_type === 'clips';
        const rec = {pk: String(m.id || m.pk).split('_')[0], code: m.code, user: m.user && m.user.username,
          type: reel ? 'reel' : m.carousel_media ? 'carousel' : m.media_type === 2 ? 'video' : 'photo',
          caption: m.caption ? m.caption.text : '', posted: new Date(m.taken_at * 1000).toISOString(),
          likes: m.like_count, plays: m.play_count, duration: m.video_duration || null,
          collections: (m.saved_collection_ids || []).map(String), feed_pos: pos++};
        s.seen++; s.pos = pos;
        if (rec.feed_pos >= FIRST && !s.stop) {
          rec.parts = [];
          for (const src of sources(m)) {
            try {
              const vr = await fetch(src.url);
              if (!vr.ok) throw new Error('media HTTP ' + vr.status);
              const b = await vr.blob();
              if (b.size > 45e6) { rec.too_large = true; s.tooLarge++; continue; }
              parts.push(b); rec.parts.push({off, bytes: b.size, mime: src.mime}); off += b.size; s.mb += b.size / 1e6;
            } catch (e) { rec.fetch_error = String(e.message || e); s.fetchErrors++; }
          }
          if (rec.parts.length) { withMedia++; s.queued++; } else delete rec.parts;
        } else s.skipped++;
        items.push(rec);
        if (withMedia >= PER || off >= MAX_MB * 1e6) await flush(false);
        if (s.stop) break;
      }
      s.pages++;
      if (!j.more_available || !j.next_max_id) { s.endOfFeed = true; break; }
      maxId = j.next_max_id;
      localStorage.setItem('igh_cursor', maxId); localStorage.setItem('igh_pos', String(pos));
      if (!s.queued) await sleep(1500);
    }
    await flush(true);
  } catch (e) { s.error = String(e.message || e); try { await flush(true); } catch (_) {} }
  s.done = true; console.log('harvest finished', s);
})();
