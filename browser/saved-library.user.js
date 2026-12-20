// ==UserScript==
// @name         Saved Library: add new saves
// @namespace    saved-library
// @version      1
// @description  While an instagram.com tab is open, adds each new saved post to your local Saved Library. Read-only on Instagram.
// @match        https://www.instagram.com/*
// @grant        GM_xmlhttpRequest
// @connect      127.0.0.1
// @run-at       document-idle
// ==/UserScript==
// Do not edit by hand: `saved-library userscript` fills in the local token. Needs `saved-library serve` running.
(function () {
  'use strict';
  const SERVER = 'http://127.0.0.1:__PORT__', TOKEN = '__TOKEN__', EVERY_MS = 10 * 60 * 1000, MAX_PAGES = 5;
  const H = {headers: {'X-IG-App-ID': '936619743392459'}, credentials: 'include'};
  let busy = false, pausedUntil = 0;

  const local = (method, path, body) => new Promise((ok, fail) => GM_xmlhttpRequest({
    method, url: SERVER + path, headers: {'X-Sync-Token': TOKEN, 'Content-Type': 'application/json'},
    data: body ? JSON.stringify(body) : undefined, timeout: 20000,
    onload: r => r.status === 200 ? ok(JSON.parse(r.responseText)) : fail(new Error('server ' + r.status)),
    onerror: () => fail(new Error('library server not running')), ontimeout: () => fail(new Error('library server timed out'))
  }));

  const toast = text => {
    const d = document.createElement('div');
    d.textContent = text;
    d.style.cssText = 'position:fixed;z-index:99999;right:16px;bottom:16px;padding:10px 14px;background:#ffd93d;color:#111;border:3px solid #111;font:700 13px system-ui;box-shadow:4px 4px 0 #111';
    document.body.appendChild(d);
    setTimeout(() => d.remove(), 4000);
  };

  async function check(why) {
    if (busy || Date.now() < pausedUntil) return;
    busy = true;
    try {
      const known = new Set(await local('GET', '/api/sync/known'));
      const base = -Math.floor(Date.now() / 1000) * 1000, fresh = [];
      let maxId = '', pages = 0;
      while (pages < MAX_PAGES) {
        const r = await fetch('/api/v1/feed/saved/posts/' + (maxId ? '?max_id=' + encodeURIComponent(maxId) : ''), H);
        if (r.status === 429 || r.status === 401 || r.status === 403) { pausedUntil = Date.now() + 3600e3; throw new Error('Instagram said ' + r.status + ', pausing 1 hour'); }
        if (!r.ok) throw new Error('feed HTTP ' + r.status);
        const j = await r.json();
        let n = 0;
        for (const {media: m} of j.items || []) {
          if (!m || known.has(m.code)) continue;
          n++;
          fresh.push({pk: String(m.id || m.pk).split('_')[0], code: m.code, user: m.user && m.user.username,
            type: m.product_type === 'clips' ? 'reel' : m.carousel_media ? 'carousel' : m.media_type === 2 ? 'video' : 'photo',
            caption: m.caption ? m.caption.text : '', posted: new Date(m.taken_at * 1000).toISOString(),
            likes: m.like_count, plays: m.play_count, duration: m.video_duration || null,
            collections: (m.saved_collection_ids || []).map(String), feed_pos: base + fresh.length});
        }
        pages++;
        if (!n || !j.more_available || !j.next_max_id) break; // a page with nothing new: the rest is known
        maxId = j.next_max_id;
        await new Promise(ok => setTimeout(ok, 1500));
      }
      if (fresh.length) {
        const out = await local('POST', '/api/sync', {items: fresh});
        toast('Saved Library: added ' + out.added.length + ' new post' + (out.added.length === 1 ? '' : 's'));
      }
      console.log('[saved-library]', why, 'new:', fresh.length);
    } catch (e) {
      console.warn('[saved-library]', e.message);
    } finally { busy = false; }
  }

  // a click on Save (or on the saved bookmark) -> check a few seconds later, once Instagram has recorded it
  document.addEventListener('click', e => {
    if (e.target.closest && e.target.closest('svg[aria-label="Save"], svg[aria-label="Remove"], svg[aria-label="Add to saved"]')) setTimeout(() => check('save click'), 4000);
  }, true);
  setTimeout(() => check('page load'), 5000);
  setInterval(() => check('timer'), EVERY_MS);
})();
