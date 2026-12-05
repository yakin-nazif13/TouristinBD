/* TouristinBD offline mode: "Save this district on this phone", the offline notice, and saved warnings.
 *
 * Works with sw.js (the service worker), which keeps every answer the site has shown. This file adds:
 *   - a "Save <district> on this phone" box on a district's page (Regions) and on Near me. It stores every
 *     answer the site needs for the district's places (hidden spots, food, getting around, warnings,
 *     quotes) in the "tbd-saved" cache, ahead of time, on Wi-Fi. Mostly text: a few MB per district.
 *   - the list of saved districts on the Saved places page, with Update and Remove.
 *   - a notice when there is no signal and the page is showing what the phone saved earlier.
 *   - sending warnings that were written with no signal, once the signal returns.
 * The interface text is English here; i18n.js translates it when the site is in Bangla.
 */
(function () {
  'use strict';

  const REG_KEY = 'tbd-offline-districts';
  const SAVED = 'tbd-saved';
  const RADII = [25, 50, 100];
  const MAX_REVIEWS = 400;
  const supported = 'serviceWorker' in navigator && 'caches' in window &&
    (location.protocol === 'https:' || location.hostname === '127.0.0.1' || location.hostname === 'localhost');
  const scriptUrl = document.currentScript && document.currentScript.src;

  // Globals from index.html's script (classic-script globals are shared across scripts)
  const g = name => { try { return eval(name); } catch (e) { return undefined; } };   // eslint-disable-line no-eval
  const apiBase = () => g('API_BASE') || location.origin;
  const qs = params => (typeof window.qs === 'function' ? window.qs(params) : '?' + new URLSearchParams(params));
  const esc = s => String(s == null ? '' : s).replace(/[&<>"']/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'})[c]);
  const today = () => { const d = new Date(), p = n => String(n).padStart(2, '0'); return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())}`; };

  function registry() { try { return JSON.parse(localStorage.getItem(REG_KEY) || '{}'); } catch (e) { return {}; } }
  function setRegistry(r) { try { localStorage.setItem(REG_KEY, JSON.stringify(r)); } catch (e) { /* storage full */ } }

  // ------------------------------------------------------------------ the offline notice
  let bar;
  function showBar(text) {
    if (!bar) {
      bar = document.createElement('div');
      bar.id = 'offlineBar'; bar.className = 'offline-bar'; bar.setAttribute('role', 'status');
      const header = document.querySelector('header.shellbar');
      (header && header.parentNode ? header.parentNode : document.body).insertBefore(bar, header ? header.nextSibling : document.body.firstChild);
    }
    bar.textContent = text; bar.hidden = false;
  }
  function hideBar() { if (bar) bar.hidden = true; }
  function onSwMessage(event) {
    const m = event.data || {};
    if (m.type === 'tbd-offline') {
      if (m.from === 'nearest') showBar(`No signal. Showing the saved information for ${m.place}, about ${m.km.toFixed(1)} km from you.`);
      else if (m.from === 'none') showBar('No signal, and this part was not saved on this phone. Save a district on Wi-Fi to use it offline.');
      else showBar('No signal. Showing what this phone saved earlier.');
    } else if (m.type === 'tbd-reports-sent') {
      showBar(m.count === 1 ? 'Your warning, saved while there was no signal, has been sent.'
        : `${m.count} warnings saved while there was no signal have been sent.`);
      setTimeout(hideBar, 8000);
    }
  }
  function flushReports() {
    if (navigator.serviceWorker && navigator.serviceWorker.controller) navigator.serviceWorker.controller.postMessage({type: 'tbd-flush-reports'});
  }

  // ------------------------------------------------------------------ saving a district
  function collectIds(obj, out) {
    if (Array.isArray(obj)) { obj.forEach(x => collectIds(x, out)); return; }
    if (!obj || typeof obj !== 'object') return;
    for (const [k, v] of Object.entries(obj)) {
      if (k === 'entity_id' && typeof v === 'string') out.entities.add(v);
      else if (k === 'review_id' && typeof v === 'string') out.reviews.add(v);
      else if (v && typeof v === 'object') collectIds(v, out);
    }
  }

  async function fetchAll(paths, cache, progress, ids) {
    let i = 0, done = 0, failed = 0;
    const saved = [];
    async function worker() {
      while (i < paths.length) {
        const p = paths[i++];
        const url = apiBase() + p;
        try {
          const res = await fetch(url, {cache: 'no-store'});
          if (res.ok) {
            await cache.put(url, res.clone());
            saved.push(p);
            if (ids) collectIds(await res.json().catch(() => null), ids);
          } else failed++;
        } catch (e) { failed++; }
        progress(++done);
      }
    }
    await Promise.all([worker(), worker(), worker(), worker()]);
    return {saved, failed};
  }

  async function saveDistrict(district, division, box) {
    if (!navigator.onLine) { render(box, district, division, 'Connect to the internet (Wi-Fi is best) to save this district.'); return; }
    if (navigator.storage && navigator.storage.persist) navigator.storage.persist().catch(() => null);
    const cache = await caches.open(SAVED);
    const status = msg => { const s = box.querySelector('.offline-status'); if (s) s.textContent = msg; };
    box.querySelector('button') && (box.querySelectorAll('button').forEach(b => { b.disabled = true; }));
    try {
      // 1. what the page needs to start, and the district's own lists
      const first = new Set(['/health', '/api/meta', '/api/near/places', '/api/browse/regions',
        '/api/browse' + qs({division, district, min_reviews: (document.getElementById('discoveryMinReviews') || {}).value || 2})]);
      for (const e of performance.getEntriesByType('resource')) {
        try {
          const u = new URL(e.name);
          if (u.origin === location.origin && (u.pathname.startsWith('/api/') || u.pathname === '/health') &&
              !/^\/api\/(admin|chat|submissions|problem-reports|compare|itinerary)/.test(u.pathname)) first.add(u.pathname + u.search);
        } catch (x) { /* not a URL */ }
      }
      const placesRes = await fetch(apiBase() + '/api/near/places');
      const places = ((await placesRes.json()).items || []).filter(p => p.district === district).map(p => p.name);
      // 2. every place in the district
      const perPlace = [];
      for (const name of places) {
        for (const r of RADII) perPlace.push('/api/near' + qs({place: name, radius_km: r}));
        perPlace.push(`/api/places/${encodeURIComponent(name)}` + qs({sample_reviews: 3}));
        perPlace.push('/api/alerts' + qs({place: name}), '/api/profile' + qs({name}), '/api/changes' + qs({name}), '/api/place-attributes' + qs({place: name}));
      }
      const ids = {entities: new Set(), reviews: new Set()};
      const firstList = [...first, ...perPlace];
      let total = firstList.length;
      status(`Saving… 0 of ${total}`);
      const a = await fetchAll(firstList, cache, n => status(`Saving… ${n} of ${total}`), ids);
      // 3. the hidden spots and reviews those answers link to
      const linked = [...[...ids.entities].map(id => `/api/entities/${encodeURIComponent(id)}`),
        ...[...ids.reviews].slice(0, MAX_REVIEWS).map(id => `/api/reviews/${encodeURIComponent(id)}`)];
      const base = firstList.length;
      total = base + linked.length;
      const b = await fetchAll(linked, cache, n => status(`Saving… ${base + n} of ${total}`));
      const reg = registry();
      reg[district] = {division, saved_at: today(), places: places.length, urls: [...a.saved, ...b.saved]};
      setRegistry(reg);
      render(box, district, division, (a.failed + b.failed) ? `${a.failed + b.failed} items could not be saved; press Update to try again.` : '');
      renderSavedList();
    } catch (e) {
      render(box, district, division, `Couldn't save it: ${e.message}.`);
    }
  }

  async function removeDistrict(district) {
    const reg = registry();
    const mine = (reg[district] || {}).urls || [];
    delete reg[district];
    const others = new Set(Object.values(reg).flatMap(d => d.urls || []));
    const cache = await caches.open(SAVED);
    for (const p of mine) if (!others.has(p)) await cache.delete(apiBase() + p);
    setRegistry(reg);
    document.querySelectorAll('.offline-box').forEach(box => render(box, box.dataset.district, box.dataset.division));
    renderSavedList();
  }

  function render(box, district, division, note) {
    const d = registry()[district];
    box.dataset.district = district; box.dataset.division = division || '';
    box.innerHTML = d
      ? `<p class="offline-title"><b>Saved on this phone</b> · ${esc(d.saved_at)} · ${d.places} places</p>
         <p class="muted small">Opens with no signal. Update it before a trip for the latest warnings.</p>
         <div class="offline-actions"><button type="button" class="ghost-btn" data-act="save">Update</button>
         <button type="button" class="link-btn" data-act="remove">Remove</button></div>
         <p class="offline-status muted small" aria-live="polite">${esc(note || '')}</p>`
      : `<p class="offline-title"><b>Going somewhere with no signal?</b></p>
         <p class="muted small">Hidden spots, food, getting around, warnings and travellers' quotes for every place in the district, to use with no signal. Mostly text: a few MB.</p>
         <div class="offline-actions"><button type="button" class="primary-btn" data-act="save">Save ${esc(district)} district on this phone</button></div>
         <p class="offline-status muted small" aria-live="polite">${esc(note || '')}</p>`;
    box.querySelectorAll('button').forEach(btn => btn.addEventListener('click', () => {
      if (btn.dataset.act === 'save') saveDistrict(district, division, box);
      else removeDistrict(district);
    }));
  }

  function ensureBox(anchor, where, id, district, division) {
    if (!anchor || !district) return;
    let box = document.getElementById(id);
    if (box && box.dataset.district === district && box.isConnected) return;
    if (!box) { box = document.createElement('section'); box.id = id; box.className = 'offline-box'; box.setAttribute('aria-label', 'Use offline'); }
    if (where === 'after') anchor.insertAdjacentElement('afterend', box);
    else anchor.insertAdjacentElement('afterbegin', box);
    render(box, district, division);
  }

  // Regions: a district is open. Near me: the district of the place being shown.
  function placeBoxes() {
    const browse = g('BROWSE');
    if (browse && browse.district) ensureBox(document.getElementById('browseHeader'), 'after', 'offlineBrowse', browse.district, browse.division);
    else { const b = document.getElementById('offlineBrowse'); if (b) b.remove(); }
    const near = g('NEAR_BODY');
    const w = near && near.where;
    const results = document.getElementById('nearResults');
    if (w && w.district && results && results.childElementCount) {
      const existing = document.getElementById('offlineNear');
      if (!existing || !results.contains(existing) || existing.dataset.district !== w.district) {
        if (existing) existing.remove();
        ensureBox(results, 'append', 'offlineNear', w.district, w.division);
        const box = document.getElementById('offlineNear');
        if (box && box.parentNode === results) results.appendChild(box);
      }
    }
  }

  function renderSavedList() {
    const anchor = document.getElementById('savedOutput');
    if (!anchor) return;
    let list = document.getElementById('offlineSavedList');
    if (!list) {
      list = document.createElement('section'); list.id = 'offlineSavedList'; list.className = 'offline-box';
      anchor.insertAdjacentElement('afterend', list);
    }
    const reg = registry();
    const names = Object.keys(reg).sort();
    list.innerHTML = `<h3>Districts saved on this phone</h3>` + (names.length
      ? `<ul class="offline-list">${names.map(n => `<li><b>${esc(n)}</b> · ${esc(reg[n].saved_at)} · ${reg[n].places} places
          <button type="button" class="link-btn" data-district="${esc(n)}" data-act="update">Update</button>
          <button type="button" class="link-btn" data-district="${esc(n)}" data-act="remove">Remove</button></li>`).join('')}</ul>`
      : `<p class="muted small">Nothing saved for offline use yet. Open a district in Regions, or search a place in Near me, and press Save on this phone.</p>`);
    list.querySelectorAll('button').forEach(btn => btn.addEventListener('click', () => {
      const n = btn.dataset.district;
      if (btn.dataset.act === 'remove') removeDistrict(n);
      else { const tmp = document.createElement('div'); list.appendChild(tmp); saveDistrict(n, reg[n].division, tmp).then(() => tmp.remove()); }
    }));
  }

  function addStyle() {
    const st = document.createElement('style');
    st.textContent = `
      .offline-bar{position:sticky;top:0;z-index:60;background:#FFF4D6;color:#3a2a00;border-bottom:2px solid #F5B014;
        padding:8px 16px;font-size:.92rem;text-align:center;}
      .offline-box{border:2px dashed var(--line, #c9c9c9);border-radius:8px;padding:12px 14px;margin:14px 0;background:var(--board, #fff);}
      .offline-box p{margin:4px 0;}
      .offline-actions{display:flex;gap:10px;align-items:center;flex-wrap:wrap;margin-top:8px;}
      .offline-list{list-style:none;padding:0;margin:8px 0 0;}
      .offline-list li{padding:6px 0;border-bottom:1px solid var(--line, #e3e3e3);}
    `;
    document.head.appendChild(st);
  }

  function start() {
    if (!supported) return;
    addStyle();
    navigator.serviceWorker.register(new URL('sw.js', scriptUrl || location.href).href).catch(() => null);
    navigator.serviceWorker.addEventListener('message', onSwMessage);
    window.addEventListener('offline', () => showBar('No signal. Showing what this phone saved earlier.'));
    window.addEventListener('online', () => { hideBar(); flushReports(); });
    if (!navigator.onLine) showBar('No signal. Showing what this phone saved earlier.');
    else flushReports();
    const watch = new MutationObserver(() => { clearTimeout(watch.t); watch.t = setTimeout(() => { placeBoxes(); if (!document.getElementById('offlineSavedList')) renderSavedList(); }, 300); });
    watch.observe(document.body, {childList: true, subtree: true});
    renderSavedList();
  }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', start);
  else start();

  window.TBD_OFFLINE = {saveDistrict, removeDistrict, registry};
})();
