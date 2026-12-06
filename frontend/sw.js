/* TouristinBD offline support (a service worker; registered by offline.js).
 *
 * The places this project is about (Hill Tracts, Sundarbans, haors, chars) often have no signal.
 *   - Every answer the site has shown is kept on the phone, so areas already viewed still open offline.
 *   - "Save this district for offline use" (offline.js) stores a district's answers ahead of time in
 *     the "tbd-saved" cache, which is never trimmed.
 *   - "Use my location" with no signal answers from the nearest saved place.
 *   - A problem report sent with no signal waits on the phone and is sent when the signal returns.
 * Nothing here needs keys or an owner's attention. Bump VERSION when this file's caching rules change.
 */
'use strict';

const VERSION = 'tbd-sw-2';
const SHELL = 'tbd-shell';      // the page itself, its scripts, the map library
const API = 'tbd-api';          // answers seen while browsing (trimmed to API_MAX)
const SAVED = 'tbd-saved';      // districts saved on purpose (never trimmed)
const TILES = 'tbd-tiles';      // map pieces already seen
const PHOTOS = 'tbd-photos';    // photos already seen
const API_MAX = 1500, TILES_MAX = 800, PHOTOS_MAX = 300;
const NETWORK_WAIT_MS = 6000;   // slow signal: after this, show the saved copy if there is one
const SHELL_FILES = ['./', './index.html', './i18n.js', './offline.js', './photos.js', './place-images.json'];

self.addEventListener('install', event => {
  event.waitUntil(caches.open(SHELL).then(c => Promise.all(SHELL_FILES.map(u => c.add(u).catch(() => null)))));
  self.skipWaiting();
});

self.addEventListener('activate', event => {
  const keep = new Set([SHELL, API, SAVED, TILES, PHOTOS]);
  event.waitUntil(caches.keys()
    .then(keys => Promise.all(keys.filter(k => k.startsWith('tbd-') && !keep.has(k)).map(k => caches.delete(k))))
    .then(() => self.clients.claim()));
});

// ------------------------------------------------------------------ helpers
const json = (body, status = 200, headers = {}) =>
  new Response(JSON.stringify(body), {status, headers: Object.assign({'Content-Type': 'application/json'}, headers)});

async function trim(name, max) {
  const c = await caches.open(name);
  const keys = await c.keys();
  for (let i = 0; i < keys.length - max; i++) await c.delete(keys[i]);
}

function timeout(ms) { return new Promise(resolve => setTimeout(() => resolve(null), ms)); }

async function tell(clientId, msg) {
  const all = clientId ? [await self.clients.get(clientId)] : await self.clients.matchAll({type: 'window'});
  for (const c of all) if (c) c.postMessage(msg);
}

async function savedCopy(request) {
  return (await caches.match(request, {cacheName: SAVED})) || (await caches.match(request, {cacheName: API}));
}

// Network first; keep a copy of every good answer. With no signal (or a very slow one), the saved copy.
async function apiRequest(event) {
  const req = event.request;
  const network = fetch(req).then(async res => {
    if (res.ok) {
      const copy = res.clone();
      event.waitUntil((async () => {
        const c = await caches.open(API);
        await c.put(req, copy.clone());
        const s = await caches.open(SAVED);
        if (await s.match(req)) await s.put(req, copy);
        await trim(API, API_MAX);
      })());
      flushReports();
    }
    return res;
  }).catch(() => null);
  const first = await Promise.race([network, timeout(NETWORK_WAIT_MS)]);
  if (first) return first;
  const saved = await savedCopy(req);
  if (saved) { tell(event.clientId, {type: 'tbd-offline', from: 'saved'}); return saved; }
  const late = await network;                    // slow, but nothing saved: keep waiting for the network
  if (late) return late;
  const url = new URL(req.url);
  if (url.pathname === '/api/near' && url.searchParams.has('lat')) {
    const near = await nearestSavedNear(Number(url.searchParams.get('lat')), Number(url.searchParams.get('lng')));
    if (near) {
      tell(event.clientId, {type: 'tbd-offline', from: 'nearest', place: near.place, km: near.km});
      return json(near.body, 200, {'X-TBD-Offline': 'nearest'});
    }
  }
  tell(event.clientId, {type: 'tbd-offline', from: 'none'});
  return json({detail: 'No signal, and this was not saved on this phone before'}, 503);
}

// "Use my location" with no signal: the saved near-me answer whose place is closest to the phone.
async function nearestSavedNear(lat, lng) {
  if (!isFinite(lat) || !isFinite(lng)) return null;
  let best = null;
  for (const name of [SAVED, API]) {
    const c = await caches.open(name);
    for (const req of await c.keys()) {
      const u = new URL(req.url);
      if (u.pathname !== '/api/near' || !u.searchParams.has('place')) continue;
      const res = await c.match(req);
      const body = await res.json().catch(() => null);
      const w = body && body.where;
      if (!w || w.lat == null) continue;
      const km = distanceKm(lat, lng, w.lat, w.lng);
      if (!best || km < best.km) best = {km, body, place: w.picked_place || w.nearest_place};
    }
  }
  if (!best || best.km > 150) return null;
  best.body.where = Object.assign({}, best.body.where, {offline_nearest_km: Math.round(best.km * 10) / 10});
  return best;
}

function distanceKm(a, b, c, d) {
  const r = x => x * Math.PI / 180;
  const h = Math.sin(r(c - a) / 2) ** 2 + Math.cos(r(a)) * Math.cos(r(c)) * Math.sin(r(d - b) / 2) ** 2;
  return 12742 * Math.asin(Math.sqrt(h));
}

// Files from other sites (map library, photos, map pieces) are fetched with CORS when the site allows it,
// so the stored copy is a normal response. Chrome counts an "opaque" (no-CORS) copy as several MB each.
function fetchKeepable(req) {
  const url = new URL(req.url);
  if (url.origin === self.location.origin) return fetch(req);
  return fetch(req.url, {mode: 'cors', credentials: 'omit'}).catch(() => fetch(req));
}

// The page and its scripts: the saved copy at once, refreshed in the background.
async function shellRequest(event, cacheName = SHELL) {
  const req = event.request;
  const cached = await caches.match(req, {cacheName});
  const network = fetchKeepable(req).then(res => {
    if (res.ok) {
      const copy = res.clone();
      event.waitUntil(caches.open(cacheName).then(c => c.put(req, copy)));
    }
    return res;
  }).catch(() => null);
  if (cached) { event.waitUntil(network); return cached; }
  const res = await network;
  if (res) return res;
  if (req.mode === 'navigate') {
    const page = await caches.match('./index.html', {cacheName: SHELL}) || await caches.match('./', {cacheName: SHELL});
    if (page) return page;
  }
  return new Response('', {status: 504});
}

// Map pieces and photos: the saved copy if there is one, else fetch and keep it.
async function keepRequest(event, cacheName, max) {
  const req = event.request;
  const cached = await caches.match(req, {cacheName});
  if (cached) return cached;
  try {
    const res = await fetchKeepable(req);
    if (res.ok) {
      const copy = res.clone();
      event.waitUntil(caches.open(cacheName).then(c => c.put(req, copy)).then(() => trim(cacheName, max)));
    }
    return res;
  } catch (e) {
    return new Response('', {status: 504});
  }
}

// ------------------------------------------------------------------ problem reports sent with no signal
const DB = 'tbd-offline', STORE = 'reports';
function db() {
  return new Promise((resolve, reject) => {
    const r = indexedDB.open(DB, 1);
    r.onupgradeneeded = () => r.result.createObjectStore(STORE, {keyPath: 'id', autoIncrement: true});
    r.onsuccess = () => resolve(r.result);
    r.onerror = () => reject(r.error);
  });
}
async function queueReport(body) {
  const d = await db();
  await new Promise((res, rej) => { const t = d.transaction(STORE, 'readwrite'); t.objectStore(STORE).add({body, at: Date.now()}); t.oncomplete = res; t.onerror = rej; });
}
let flushing = false;
async function flushReports() {
  if (flushing) return;
  flushing = true;
  try {
    const d = await db();
    const items = await new Promise((res, rej) => { const r = d.transaction(STORE).objectStore(STORE).getAll(); r.onsuccess = () => res(r.result); r.onerror = rej; });
    let sent = 0;
    for (const it of items) {
      try {
        const res = await fetch('/api/problem-reports', {method: 'POST', headers: {'Content-Type': 'application/json'}, body: it.body});
        if (res.status === 429) break;   // too many sent for now: keep it and every later one for the next try
        if (res.ok || (res.status >= 400 && res.status < 500)) {   // sent, or refused for good: stop retrying either way
          await new Promise(r => { const t = d.transaction(STORE, 'readwrite'); t.objectStore(STORE).delete(it.id); t.oncomplete = r; t.onerror = r; });
          if (res.ok) sent++;
        }
      } catch (e) { break; }   // still no signal
    }
    if (sent) tell(null, {type: 'tbd-reports-sent', count: sent});
  } catch (e) { /* IndexedDB unavailable */ } finally { flushing = false; }
}

async function reportRequest(event) {
  const body = await event.request.clone().text();
  try {
    return await fetch(event.request);
  } catch (e) {
    await queueReport(body);
    if (self.registration.sync) self.registration.sync.register('tbd-reports').catch(() => null);
    let report = {};
    try { report = JSON.parse(body); } catch (x) { /* keep empty */ }
    return json({queued: true, report: {place: report.place, kind: report.kind}}, 202);
  }
}

self.addEventListener('message', event => {
  if (event.data && event.data.type === 'tbd-flush-reports') event.waitUntil(flushReports());
});
self.addEventListener('sync', event => {
  if (event.tag === 'tbd-reports') event.waitUntil(flushReports());
});

// ------------------------------------------------------------------ routing
self.addEventListener('fetch', event => {
  const req = event.request;
  const url = new URL(req.url);
  const same = url.origin === self.location.origin;
  if (same && req.method === 'POST' && url.pathname === '/api/problem-reports') { event.respondWith(reportRequest(event)); return; }
  if (req.method !== 'GET') return;
  if (same && url.pathname.startsWith('/api/admin')) return;          // the owner panel never comes from a saved copy
  if (same && (url.pathname.startsWith('/api/') || url.pathname === '/health')) {
    event.respondWith(apiRequest(event)); return;
  }
  if (same && url.pathname.startsWith('/app/') && !url.pathname.startsWith('/app/admin')) { event.respondWith(shellRequest(event)); return; }
  if (url.hostname === 'unpkg.com' || url.hostname === 'cdn.jsdelivr.net') { event.respondWith(shellRequest(event)); return; }
  if (/(^|\.)tile\.openstreetmap\.org$/.test(url.hostname)) { event.respondWith(keepRequest(event, TILES, TILES_MAX)); return; }
  if (url.hostname === 'upload.wikimedia.org' || url.hostname === 'thumb.wikimedia.org') {
    if (/\.(webm|mov|mp4)$/i.test(url.pathname)) return;                // the opening film is never stored
    event.respondWith(keepRequest(event, PHOTOS, PHOTOS_MAX)); return;
  }
});
