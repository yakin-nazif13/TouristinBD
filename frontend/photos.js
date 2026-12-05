/* TouristinBD: photos from visitors, on each place's page.
 *
 * Stored in the owner's Supabase project (config/supabase_setup.sql): the files in the public
 * "visitor-photos" bucket, one row per photo in visitor_photos. Uses the sign-in that saved places
 * already use (index.html, ACCOUNT). Rules, enforced by the database itself, not by this page:
 *   - adding or reporting a photo needs Google sign-in (one report per person per photo);
 *   - a photo reported by 3 different people is hidden automatically;
 *   - at most 20 photos per person per day, 3 MB each, JPEG/PNG/WebP.
 * Photos are made smaller on the phone before upload (longest side 1600 px), so most are under 1 MB.
 * When Supabase is not set up, the section does not appear at all.
 * The interface text is English here; i18n.js translates it when the site is in Bangla.
 */
(function () {
  'use strict';

  const BUCKET = 'visitor-photos';
  const MAX_SIDE = 1600;
  const esc = s => String(s == null ? '' : s).replace(/[&<>"']/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'})[c]);
  const account = () => { try { return ACCOUNT; } catch (e) { return null; } };   // eslint-disable-line no-undef
  let current = null;   // the place whose page is open

  function client() { const a = account(); return a && a.client ? a.client : null; }
  function user() { const a = account(); return a ? a.user : null; }

  function box() {
    let el = document.getElementById('visitorPhotos');
    const gallery = document.getElementById('nearGallery');
    if (!gallery) return null;
    if (!el) {
      el = document.createElement('section');
      el.id = 'visitorPhotos'; el.className = 'visitor-photos'; el.setAttribute('aria-label', 'Photos from visitors');
    }
    if (el.previousElementSibling !== gallery) gallery.insertAdjacentElement('afterend', el);
    return el;
  }

  async function show(place) {
    current = place;
    const el = box();
    if (!el) return;
    const c = client();
    if (!c) { el.hidden = true; el.innerHTML = ''; return; }
    el.hidden = false;
    el.innerHTML = `<h3>Photos from visitors</h3><p class="muted small">Loading photos…</p>`;
    const {data, error} = await c.from('visitor_photos').select('id, path, caption, created_at')
      .eq('place_name', place).order('created_at', {ascending: false}).limit(24);
    if (current !== place) return;   // another place was opened meanwhile
    const photos = error ? [] : (data || []);
    const url = p => c.storage.from(BUCKET).getPublicUrl(p.path).data.publicUrl;
    el.innerHTML = `<h3>Photos from visitors</h3>
      ${photos.length ? `<div class="vp-grid">${photos.map(p => `
        <figure class="vp-item" data-id="${esc(p.id)}">
          <a href="${esc(url(p))}" target="_blank" rel="noopener"><img src="${esc(url(p))}" alt="${esc(p.caption || 'Photo from a visitor')}" loading="lazy" decoding="async"></a>
          <figcaption>${p.caption ? `<span lang="${/[ঀ-৿]/.test(p.caption) ? 'bn' : 'en'}">${esc(p.caption)}</span> · ` : ''}${esc(String(p.created_at).slice(0, 10))}
            <button type="button" class="link-btn vp-report">Report this photo</button></figcaption>
        </figure>`).join('')}</div>`
      : `<p class="muted small">${error ? "Visitors' photos could not be loaded just now." : 'No photos from visitors yet. Be the first.'}</p>`}
      <div class="vp-add">${addForm()}</div>
      <p class="vp-status muted small" role="status" aria-live="polite"></p>`;
    el.querySelectorAll('.vp-report').forEach(b => b.addEventListener('click', () => report(b.closest('.vp-item').dataset.id, b)));
    wireForm(el, place);
  }

  function addForm() {
    if (!user()) {
      return `<button type="button" class="ghost-btn vp-signin">Sign in with Google to add a photo</button>`;
    }
    return `<form class="vp-form" novalidate>
        <label>Add a photo you took here <input type="file" accept="image/jpeg,image/png,image/webp" class="vp-file" required></label>
        <label>Caption (optional) <input type="text" maxlength="200" class="vp-caption" placeholder="e.g. The view from the helipad at sunset"></label>
        <button type="submit" class="primary-btn">Add photo</button>
        <p class="muted small">Only photos you took yourself, without faces of people who did not agree. A photo reported by 3 people is hidden automatically.</p>
      </form>`;
  }

  function wireForm(el, place) {
    const signin = el.querySelector('.vp-signin');
    if (signin) signin.addEventListener('click', () => {
      const c = client();
      if (c) c.auth.signInWithOAuth({provider: 'google', options: {redirectTo: location.href}});
    });
    const form = el.querySelector('.vp-form');
    if (form) form.addEventListener('submit', e => { e.preventDefault(); upload(place, form); });
  }

  function status(msg) { const s = document.querySelector('#visitorPhotos .vp-status'); if (s) s.textContent = msg; }

  // Make the photo smaller on the phone: longest side at most 1600 px, JPEG.
  async function shrink(file) {
    const bmp = await createImageBitmap(file);
    const k = Math.min(1, MAX_SIDE / Math.max(bmp.width, bmp.height));
    const canvas = document.createElement('canvas');
    canvas.width = Math.round(bmp.width * k); canvas.height = Math.round(bmp.height * k);
    canvas.getContext('2d').drawImage(bmp, 0, 0, canvas.width, canvas.height);
    if (bmp.close) bmp.close();
    return await new Promise(res => canvas.toBlob(res, 'image/jpeg', 0.82));
  }

  async function upload(place, form) {
    const c = client(), u = user();
    const file = form.querySelector('.vp-file').files[0];
    if (!c || !u) return status('Sign in with Google to add a photo.');
    if (!file) return status('Choose a photo first.');
    if (!/^image\//.test(file.type)) return status('That file is not a photo.');
    const btn = form.querySelector('button[type=submit]');
    btn.disabled = true;
    status('Uploading…');
    try {
      const blob = await shrink(file);
      if (!blob || blob.size > 3 * 1024 * 1024) throw new Error('the photo is too large');
      const path = `${u.id}/${Date.now()}-${Math.random().toString(36).slice(2, 8)}.jpg`;
      const up = await c.storage.from(BUCKET).upload(path, blob, {contentType: 'image/jpeg', upsert: false});
      if (up.error) throw new Error(up.error.message);
      const caption = form.querySelector('.vp-caption').value.trim() || null;
      const row = await c.from('visitor_photos').insert({place_name: place, path, caption});
      if (row.error) {
        await c.storage.from(BUCKET).remove([path]);
        throw new Error(/row-level security/i.test(row.error.message) ? 'the daily limit of 20 photos is reached' : row.error.message);
      }
      await show(place);
      status('Thank you. Your photo is now on this page.');
    } catch (e) {
      status(`Not added: ${e.message}.`);
      btn.disabled = false;
    }
  }

  async function report(id, btn) {
    const c = client();
    if (!c || !user()) return status('Sign in with Google to report a photo.');
    btn.disabled = true;
    const {error} = await c.from('photo_reports').insert({photo_id: id});
    if (!error) { btn.textContent = 'Reported'; status('Thank you. A photo reported by 3 people is hidden automatically.'); return; }
    if (error.code === '23505') { btn.textContent = 'Reported'; status('You have already reported this photo.'); return; }
    btn.disabled = false;
    status(`Not reported: ${error.message}.`);
  }

  function addStyle() {
    const st = document.createElement('style');
    st.textContent = `
      .visitor-photos{margin:16px 0;}
      .visitor-photos h3{margin:0 0 8px;}
      .vp-grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(150px,1fr));gap:10px;}
      .vp-item{margin:0;border:2px solid var(--ink, #222);border-radius:6px;overflow:hidden;background:var(--board, #fff);}
      .vp-item img{display:block;width:100%;aspect-ratio:4/3;object-fit:cover;}
      .vp-item figcaption{font-size:.75rem;padding:6px 8px;color:var(--ink-2, #444);}
      .vp-form{display:grid;gap:8px;margin-top:10px;max-width:520px;}
      .vp-form label{display:grid;gap:4px;font-size:.9rem;}
      .vp-add{margin-top:10px;}
    `;
    document.head.appendChild(st);
  }

  function start() {
    addStyle();
    const original = window.openNearPlace;
    if (typeof original !== 'function') return;
    window.openNearPlace = function (name) {
      const out = original.apply(this, arguments);
      show(name);
      return out;
    };
    // after signing in (or out), redraw the section of the open place
    let wasUser = null;
    setInterval(() => {
      const now = user() ? user().id : null;
      if (now !== wasUser) { wasUser = now; if (current && document.getElementById('visitorPhotos')) show(current); }
    }, 1500);
  }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', start);
  else start();

  window.TBD_PHOTOS = {show};
})();
