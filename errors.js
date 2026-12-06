/* Error watching (6 Dec 2026): tells the site app when a script on this site fails, or one of its own files doesn't
   load, so it shows in the admin's Errors section (site-app/app/errors.py). Loaded first, so it catches the rest.
   It sends the error, the script's file and line, and the page's path: never the query string, cookies or anything
   typed. Errors from other sites' scripts (browser extensions, Google Tag Manager) and dropped connections are left
   out, and a page sends at most 5 reports. If the site app can't be reached, nothing else happens. */
(() => {
  'use strict';

  const MOST = 5;
  const sent = new Set();
  const here = location.origin;
  const ours = (url) => {
    if (!url) return false;
    try { return new URL(url, location.href).origin === here; } catch (e) { return false; }
  };
  const path = (url) => {
    try { return new URL(url, location.href).pathname; } catch (e) { return ''; }
  };
  // a connection dropping or a request being cancelled isn't a bug on the site
  const NOISE = /^(Script error\.?|Failed to fetch|Load failed|NetworkError when attempting to fetch resource\.?|The (user aborted a|operation was aborted).*|AbortError.*|ResizeObserver loop.*)$/i;

  const report = (error) => {
    const message = String(error.message || '').slice(0, 2000);
    if (!message || NOISE.test(message)) return;
    const key = `${message}|${error.source || ''}|${error.line || ''}`;
    if (sent.has(key) || sent.size >= MOST) return;
    sent.add(key);
    const body = JSON.stringify({
      message,
      source: error.source ? path(error.source) : null,
      line: error.line || null,
      column: error.column || null,
      stack: error.stack ? String(error.stack).replace(new RegExp(here.replace(/[.*+?^${}()|[\]\\]/g, '\\$&'), 'g'), '').slice(0, 20000) : null,
      page: location.pathname,
    });
    try {
      fetch('/api/errors', {
        method: 'POST', credentials: 'same-origin', keepalive: true, body,
        headers: { 'Content-Type': 'application/json', 'X-Requested-With': 'richardshealth' },
      }).catch(() => {});
    } catch (e) { /* nothing to do */ }
  };

  // a script error, or (in the capture phase) one of the site's own scripts, style sheets or images not loading
  window.addEventListener('error', (e) => {
    const el = e.target;
    if (el && el !== window && el.tagName) {
      const url = el.src || el.href;
      if (ours(url)) report({ message: `Couldn’t load ${el.tagName.toLowerCase()} ${path(url)}`, source: url });
      return;
    }
    if (!ours(e.filename)) return; // another site's script, or a browser extension
    report({ message: e.message, source: e.filename, line: e.lineno, column: e.colno, stack: e.error && e.error.stack });
  }, true);

  window.addEventListener('unhandledrejection', (e) => {
    const r = e.reason;
    const stack = r && r.stack ? String(r.stack) : '';
    // only promises from the site's own scripts (an extension's would name its own files)
    if (stack && !stack.includes(here) && /(https?|chrome-extension|moz-extension|safari-web-extension):\/\//.test(stack)) return;
    report({ message: r instanceof Error ? `${r.name}: ${r.message}` : `Unhandled promise: ${String(r)}`, stack });
  });

  // for checking it works: hdErrors.test() in the browser console
  window.hdErrors = { test: () => setTimeout(() => { throw new Error('A test error from hdErrors.test()'); }) };
})();
