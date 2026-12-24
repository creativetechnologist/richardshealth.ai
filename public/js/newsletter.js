/* The newsletter pop-up (6 Dec 2026). After a visitor has spent DELAY seconds on the site (counted across pages in
   the tab, only while it is showing), it offers the newsletter, with a choice of weekly, monthly or occasionally,
   and posts the sign-up to the site app (site-app/app/newsletter.py).
   It shows once: not again for 30 days after "No thanks", and never after signing up, or to someone signed in who
   is already on the list. Anything with data-newsletter-open (the footer's "Newsletter" link) opens it at any time.
   Add ?hd-newsletter=1 to any address to see it straight away. */
(() => {
  'use strict';

  const DELAY = 20;                 // seconds on the site before it offers itself
  const AGAIN_DAYS = 30;            // after "No thanks"
  const KEY = 'hd-newsletter';      // localStorage: "joined", or when it was turned down
  const SPENT = 'hd-newsletter-s';  // sessionStorage: seconds spent so far in this tab
  const store = {
    get: (s, k) => { try { return s.getItem(k); } catch (e) { return null; } },
    set: (s, k, v) => { try { s.setItem(k, v); } catch (e) { /* private browsing */ } },
  };
  if (location.pathname.startsWith('/admin')) return;

  const h = (tag, attrs, ...kids) => {
    const el = attrs && attrs.ns ? document.createElementNS('http://www.w3.org/2000/svg', tag) : document.createElement(tag);
    for (const [k, v] of Object.entries(attrs || {})) {
      if (k === 'ns' || v === null || v === undefined || v === false) continue;
      if (k === 'class') el.setAttribute('class', v);
      else if (k.startsWith('on')) el.addEventListener(k.slice(2), v);
      else el.setAttribute(k, v === true ? '' : v);
    }
    for (const kid of kids.flat(Infinity)) if (kid !== null && kid !== undefined && kid !== false) el.append(kid);
    return el;
  };
  const svg = (tag, attrs, ...kids) => h(tag, { ns: true, ...attrs }, ...kids);

  const OPTIONS = [
    ['weekly', 'Weekly', 'A short roundup each week'],
    ['monthly', 'Monthly', 'The month, in data'],
    ['occasional', 'Occasionally', 'Only the big moments'],
  ];

  // a weight line, falling over three years with the ups and downs a real one has (drawn, not plotted)
  const LINE = 'M4 14 C20 13 26 18 38 17 S58 22 70 26 S92 24 102 33 S124 40 136 44 S154 41 166 52 S190 60 202 63 S226 66 238 72 S250 74 256 75';

  let dialog = null;
  let opener = null;

  const build = () => {
    const status = h('p', { class: 'hd-nl__error', role: 'alert' });
    const email = h('input', { type: 'email', id: 'hd-nl-email', name: 'email', required: true, maxlength: 254,
      autocomplete: 'email', inputmode: 'email', placeholder: 'you@example.com' });
    const choice = h('fieldset', { class: 'hd-nl__freq' }, h('legend', {}, 'How often would you like to hear?'),
      OPTIONS.map(([value, name, hint]) => h('label', { class: 'hd-nl__opt' },
        h('input', { type: 'radio', name: 'frequency', value, checked: value === 'monthly' }),
        h('span', { class: 'hd-nl__opt-name' }, name), h('span', { class: 'hd-nl__opt-hint' }, hint))));
    const go = h('button', { type: 'submit', class: 'hd-nl__go' }, 'Count me in');
    const form = h('form', { class: 'hd-nl__form', novalidate: true },
      choice,
      h('div', { class: 'hd-nl__field' }, h('label', { for: 'hd-nl-email' }, 'Your email address'),
        h('div', { class: 'hd-nl__row' }, email, go)),
      // a box bots fill in and people never see
      h('div', { class: 'hd-nl__trap', 'aria-hidden': 'true' },
        h('label', {}, 'Leave this empty', h('input', { type: 'text', name: 'website', tabindex: '-1', autocomplete: 'off' }))),
      status,
      h('p', { class: 'hd-nl__small' }, 'Free, and no spam. Every email has a one-click unsubscribe. The ',
        h('a', { href: '/privacy-policy' }, 'privacy policy'), ' says what’s kept.'));

    // weight lost since the peak, live from body_kpis (24 Dec 2026: was a fixed "54 kg (8 stone)", which went stale)
    const lost = (() => {
      try {
        const s = window.dash && dash.data('body_kpis');
        const r = s && s.status === 'ok' && Array.isArray(s.data) ? s.data.find((x) => x.metric === 'weight') : null;
        const kg = r && r.delta_dir === 'down' ? +r.delta_abs : NaN;
        if (!(kg > 0)) return null;
        const lb = Math.round(kg * 2.20462), st = Math.floor(lb / 14), rest = lb % 14;
        return { kg: Math.round(kg), st: rest ? `${st} st ${rest} lb` : `${st} stone` };
      } catch (e) { return null; }
    })();
    const heading = h('h2', { id: 'hd-nl-title', class: 'hd-nl__title' }, 'Follow the numbers as they change');
    const body = h('div', { class: 'hd-nl__body' },
      h('p', { class: 'hd-nl__eyebrow' }, 'The Richard’s Health newsletter'),
      heading,
      h('p', { class: 'hd-nl__lede', id: 'hd-nl-desc' }, `${lost ? `I’ve lost ${lost.kg} kg (${lost.st}) since my heaviest` : 'I’ve lost a lot of weight'}, I’m off the diabetes tablets, and I still measure everything. Get my new readings, and what’s working and what isn’t, in your inbox.`),
      form);

    const photo = h('div', { class: 'hd-nl__photo', 'aria-hidden': 'true', hidden: true });
    const panel = h('div', { class: 'hd-nl__panel', 'aria-hidden': 'true' },
      photo,
      h('p', { class: 'hd-nl__fig' }, h('b', {}, lost ? String(lost.kg) : '—'), h('span', {}, 'kg')),
      h('p', { class: 'hd-nl__fig-label' }, 'lost, and off the diabetes tablets'),
      svg('svg', { class: 'hd-nl__line', viewBox: '0 0 260 84', focusable: 'false' },
        svg('path', { class: 'hd-nl__grid', d: 'M0 83.5H260' }),
        svg('path', { class: 'hd-nl__path', d: LINE, pathLength: '1' }),
        svg('circle', { class: 'hd-nl__dot', cx: '256', cy: '75', r: '3.5' })),
      h('p', { class: 'hd-nl__src' }, 'Withings Scale · Oura Ring · NHS record'));

    const close = h('button', { type: 'button', class: 'hd-nl__x', 'aria-label': 'Close' },
      svg('svg', { viewBox: '0 0 24 24', width: '20', height: '20', 'aria-hidden': 'true', focusable: 'false' },
        svg('path', { d: 'M6 6l12 12M18 6L6 18' })));
    const later = h('button', { type: 'button', class: 'hd-nl__later' }, 'No thanks');

    const box = h('dialog', { class: 'hd-nl', 'aria-labelledby': 'hd-nl-title', 'aria-describedby': 'hd-nl-desc' },
      h('div', { class: 'hd-nl__card' }, panel, h('div', { class: 'hd-nl__main' }, body, later), close));

    const dismiss = () => {
      if (store.get(localStorage, KEY) !== 'joined') store.set(localStorage, KEY, String(Date.now()));
      box.classList.add('is-closing');
      setTimeout(() => { box.classList.remove('is-closing'); box.close(); }, matchMedia('(prefers-reduced-motion: reduce)').matches ? 0 : 160);
    };
    close.addEventListener('click', dismiss);
    later.addEventListener('click', dismiss);
    box.addEventListener('cancel', (e) => { e.preventDefault(); dismiss(); }); // Escape
    box.addEventListener('click', (e) => { if (e.target === box) dismiss(); }); // outside the card
    box.addEventListener('close', () => { if (opener && opener.focus) opener.focus(); opener = null; });

    form.addEventListener('submit', async (e) => {
      e.preventDefault();
      status.textContent = '';
      const address = email.value.trim();
      if (!/^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(address)) {
        status.textContent = 'Please enter a valid email address.';
        email.setAttribute('aria-invalid', 'true');
        email.focus();
        return;
      }
      email.removeAttribute('aria-invalid');
      if (form.getAttribute('aria-busy') === 'true') return;
      form.setAttribute('aria-busy', 'true');
      go.disabled = true;
      go.textContent = 'Signing you up…';
      try {
        const r = await fetch('/api/newsletter', {
          method: 'POST', credentials: 'same-origin',
          headers: { 'Content-Type': 'application/json', 'X-Requested-With': 'richardshealth' },
          body: JSON.stringify({ email: address, frequency: form.elements.frequency.value,
            page: location.href.slice(0, 2000), website: form.elements.website.value || null }),
        });
        let data = null;
        try { data = await r.json(); } catch (err) { /* not JSON */ }
        if (!r.ok) throw new Error((data && data.error) || 'Something went wrong. Please try again.');
        store.set(localStorage, KEY, 'joined');
        const done = h('h2', { id: 'hd-nl-title', class: 'hd-nl__title', tabindex: '-1' }, 'You’re in. Thank you.');
        body.replaceChildren(
          svg('svg', { class: 'hd-nl__tick', viewBox: '0 0 48 48', 'aria-hidden': 'true', focusable: 'false' },
            svg('circle', { cx: '24', cy: '24', r: '22' }), svg('path', { d: 'M15 24.5l6.5 6.5L33.5 18', pathLength: '1' })),
          done,
          h('p', { class: 'hd-nl__lede', id: 'hd-nl-desc' }, data.message,
            ' Every email has a link to change how often, or to unsubscribe.'));
        later.textContent = 'Back to the site';
        done.focus();
      } catch (err) {
        status.textContent = err.message === 'Failed to fetch' ? 'The site can’t be reached just now. Please try again.' : err.message;
        go.disabled = false;
        go.textContent = 'Count me in';
      } finally {
        form.removeAttribute('aria-busy');
      }
    });

    // Richard's 2026 photo, as a small tile, once the page has drawn it (the dashboard's masthead loads it)
    box.paintPhoto = () => {
      const tries = Date.now();
      const look = () => {
        const image = [...document.querySelectorAll('[data-photo="2026"]')].map((el) => el.style.backgroundImage)
          .find((bg) => bg && bg !== 'none');
        if (image) { photo.style.backgroundImage = image; photo.hidden = false; return; }
        if (box.open && Date.now() - tries < 8000) setTimeout(look, 400); // still loading
      };
      if (photo.hidden) setTimeout(look, 0);
    };
    document.body.append(box);
    return box;
  };

  const open = (from) => {
    if (typeof HTMLDialogElement !== 'function') return;
    dialog = dialog || build();
    if (dialog.open) return;
    opener = from || document.activeElement;
    dialog.paintPhoto();
    dialog.showModal();
    const first = dialog.querySelector('input[type="email"]');
    if (first) first.focus({ preventScroll: true });
  };

  // ---- when to offer it -------------------------------------------------------------------------------------------
  const turnedDown = () => {
    const v = store.get(localStorage, KEY);
    if (v === 'joined') return true;
    return v && Date.now() - Number(v) < AGAIN_DAYS * 864e5;
  };
  const alreadyOn = async () => { // someone signed in who is on the list already
    try {
      const r = await fetch('/api/me', { credentials: 'same-origin', headers: { Accept: 'application/json' } });
      const me = r.ok ? await r.json() : null;
      return Boolean(me && me.newsletter);
    } catch (e) { return false; }
  };
  const offer = async () => {
    if (turnedDown() || document.querySelector('dialog[open]')) return;
    if (await alreadyOn()) { store.set(localStorage, KEY, 'joined'); return; }
    open(null);
  };

  document.addEventListener('click', (e) => {
    const a = e.target.closest('[data-newsletter-open]');
    if (!a || e.button !== 0 || e.metaKey || e.ctrlKey) return;
    e.preventDefault();
    open(a);
  }, true);

  // the address as it was loaded: the site tidies the one in the address bar before this runs
  const loadedAs = (() => { try { return performance.getEntriesByType('navigation')[0].name; } catch (e) { return ''; } })();
  if (/[?&]hd-newsletter=1\b/.test(location.search + loadedAs)) { setTimeout(() => open(null), 300); return; }
  if (turnedDown()) return;
  let spent = Number(store.get(sessionStorage, SPENT)) || 0;
  const tick = setInterval(() => {
    if (document.visibilityState !== 'visible') return;
    spent += 1;
    store.set(sessionStorage, SPENT, String(spent));
    if (spent >= DELAY) { clearInterval(tick); offer(); }
  }, 1000);
})();
