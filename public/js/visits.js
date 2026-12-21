/* Visits (6 Dec 2026): tells the site app about each page view, for the admin's Visitors section
   (site-app/app/visits.py), including pages the site switches to without loading a new one.
   It sends the page's address, the address the visitor came from, the page's title, the screen and window size,
   the time zone and languages, and an id for this browser tab (kept in sessionStorage, so it goes when the tab
   closes; no cookie). The site app adds the visitor's address and browser.
   Nothing is sent if the visitor has turned analytics off with "Turn off cookies please", or their browser sends
   Global Privacy Control (the same check as Google Analytics, in the page's head), or on this Mac (serve.py). */
(() => {
  'use strict';

  const KEY = 'hd-analytics-consent';
  const TAB = 'hd-visit-tab';
  const stored = () => { try { return localStorage.getItem(KEY); } catch (e) { return null; } };
  const allowed = () => stored() !== 'denied' && !(stored() === null && navigator.globalPrivacyControl === true);
  if (['localhost', '127.0.0.1', '[::1]', ''].includes(location.hostname) && !/[?&]hd-visits=1\b/.test(location.search)) return;

  const newId = () => (crypto.randomUUID ? crypto.randomUUID() : `${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 12)}`);
  let tab = null;
  let landing = false;
  try {
    tab = sessionStorage.getItem(TAB);
    if (!tab) { tab = newId(); sessionStorage.setItem(TAB, tab); landing = true; }
  } catch (e) { landing = true; }

  const size = (w, h) => (w && h ? `${Math.round(w)}x${Math.round(h)}` : null);
  const navigation = () => {
    try { return (performance.getEntriesByType('navigation')[0] || {}).type || null; } catch (e) { return null; }
  };

  let last = null;
  const send = (referrer, how) => {
    if (!allowed() || location.href === last) return;
    last = location.href;
    const body = JSON.stringify({
      url: location.href.slice(0, 2000),
      referrer: referrer ? String(referrer).slice(0, 2000) : null,
      title: (document.title || '').slice(0, 500) || null,
      session: tab,
      landing,
      navigation: how,
      screen: size(screen.width, screen.height),
      viewport: size(innerWidth, innerHeight),
      pixel_ratio: devicePixelRatio || null,
      timezone: (() => { try { return Intl.DateTimeFormat().resolvedOptions().timeZone || null; } catch (e) { return null; } })(),
      languages: (navigator.languages || [navigator.language]).filter(Boolean).join(',').slice(0, 200) || null,
      connection: (navigator.connection && navigator.connection.effectiveType) || null,
      webdriver: navigator.webdriver === true,
    });
    landing = false;
    try {
      fetch('/api/visits', {
        method: 'POST', credentials: 'same-origin', keepalive: true, body,
        headers: { 'Content-Type': 'application/json', 'X-Requested-With': 'richardshealth' },
      }).catch(() => {});
    } catch (e) { /* nothing to do */ }
  };

  // pages the site switches to itself (pages.js, top.js, comments.js): the page before is where it came from
  const switched = () => {
    const before = last;
    setTimeout(() => send(before, 'in-page'), 0); // after the page has set its new title
  };
  for (const name of ['pushState', 'replaceState']) {
    const original = history[name];
    history[name] = function (...args) {
      const result = original.apply(this, args);
      // replaceState only tidies the address of the page already counted, unless it moves to another page
      if (name === 'pushState' || (last && new URL(location.href).pathname !== new URL(last).pathname)) switched();
      return result;
    };
  }
  addEventListener('popstate', switched);

  // the page itself, once its title is set
  const first = () => send(document.referrer, navigation());
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', first, { once: true });
  else first();
})();
