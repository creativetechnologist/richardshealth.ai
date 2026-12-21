/* Pages: the dashboard and the extra pages are sections of this one page. The left-hand menu shows one at a time.
   Where the page shell gives routes (window.HD_ROUTES, 4 Dec 2026), each page has its own address, title and
   description, and Back and Forward work. Without them the page falls back to #page links.
   Since 18 Dec 2026 each part of the dashboard is a page of its own (data-dash-page), with previous and next
   buttons (.hd-pager) that the left and right arrow keys also follow. Old /#section links open the right page. */
(() => {
  const routes = window.HD_ROUTES || null;
  const setMeta = (id) => {
    const r = routes && routes[id];
    if (!r) return;
    document.title = r.title;
    const url = new URL(r.path, r.origin || location.origin).href;
    const set = (sel, attr, v) => { const el = document.head.querySelector(sel); if (el) el.setAttribute(attr, v); };
    set('meta[name="description"]', 'content', r.description);
    set('link[rel="canonical"]', 'href', url);
    set('meta[property="og:url"]', 'content', url);
    set('meta[property="og:title"]', 'content', r.title);
    set('meta[property="og:description"]', 'content', r.description);
    set('meta[name="twitter:title"]', 'content', r.title);
    set('meta[name="twitter:description"]', 'content', r.description);
  };
  // The title and description change before the address does (18 Dec 2026), so Google Analytics, which counts a
  // page view when the address changes ("page changes based on browser history events"), records the new title.
  const go = (id, push, hash = '') => {
    const r = routes[id];
    setMeta(id);
    if (location.pathname !== r.path || location.hash !== hash) {
      try { history[push ? 'pushState' : 'replaceState']({ hdPage: id }, '', r.path + hash); } catch (e) { /* ignore */ }
    }
  };
  const pages = () => [...document.querySelectorAll('.hd-page')];
  const pageOf = (id) => {
    const el = id ? document.getElementById(id) : null;
    const p = el ? el.closest('.hd-page') : null;
    return p ? p.id : null;
  };
  const show = (id, opts = {}) => {
    const list = pages();
    const page = list.find((p) => p.id === id);
    if (!page) return;
    list.forEach((p) => { p.hidden = p.id !== id; });
    document.querySelectorAll('.hd-side__page[data-page-link], .hd-side__sub a[data-page-link]').forEach((a) => {
      const on = a.dataset.pageLink === id;
      if (on) a.setAttribute('aria-current', 'page');
      else a.removeAttribute('aria-current');
      if (a.closest('.hd-side__sub')) a.classList.toggle('is-current', on);
    });
    // data-only-page may list several pages (the dashboard's own menu shows on each of its pages)
    document.querySelectorAll('[data-only-page]').forEach((el) => { el.hidden = !el.dataset.onlyPage.split(' ').includes(id); });
    document.querySelectorAll('[data-not-page]').forEach((el) => { el.hidden = el.dataset.notPage === id; });
    if (opts.link !== false) {
      if (routes && routes[id]) go(id, opts.push, opts.hash || '');
      else dash.setLink(id);
    }
    // Figures, photos and charts on a page that was hidden are drawn again once it shows, at their real width
    // (22 Nov 2026; every drawing on the page since the dashboard's own pages, 18 Dec 2026).
    if (opts.redraw !== false) {
      const names = new Set(['v', 'mast-photo', ...[...page.querySelectorAll('[data-draw]')].map((el) => el.dataset.draw)]);
      requestAnimationFrame(() => names.forEach((n) => { try { dash.draw(n); } catch (err) { /* nothing to draw */ } }));
    }
    if (opts.top) {
      const root = document.getElementById('hd');
      if (root) root.scrollIntoView({ block: 'start' });
    }
    // a page that draws itself (comments.js) hears that it is showing
    document.dispatchEvent(new CustomEvent('hd:page', { detail: { id } }));
  };
  // one listener for every page link, so links drawn later (comments.js) work too; Cmd- or Ctrl-click opens a new tab
  document.addEventListener('click', (e) => {
    const a = e.target.closest('a[data-page-link]');
    if (!a || e.button !== 0 || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey) return;
    e.preventDefault();
    show(a.dataset.pageLink, { top: true, push: true });
  });
  // A plain #link to something on another page (a top-bar figure, "See data status", an old link in the copy)
  // opens that page, then goes to the thing itself (18 Dec 2026). Capture, so it runs before the link's own
  // handler, which then finds its target showing.
  const current = () => (pages().find((p) => !p.hidden) || {}).id;
  document.addEventListener('click', (e) => {
    const a = e.target.closest('a[href^="#"]:not([data-page-link])');
    if (!a || e.button !== 0 || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey) return;
    const target = document.getElementById(a.getAttribute('href').slice(1));
    const p = target ? pageOf(target.id) : null;
    if (!p || p === current()) return;
    e.preventDefault();
    const deep = target.id !== p && !target.matches('.hd-section');
    show(p, { top: !deep, push: true, hash: deep ? `#${target.id}` : '' });
    if (deep) requestAnimationFrame(() => target.scrollIntoView({ block: 'start' }));
  }, true);
  // the left and right arrow keys follow the page's previous and next buttons, except while typing
  document.addEventListener('keydown', (e) => {
    if (e.defaultPrevented || e.altKey || e.ctrlKey || e.metaKey || e.shiftKey) return;
    if (e.key !== 'ArrowLeft' && e.key !== 'ArrowRight') return;
    const t = e.target;
    if (t && (t.isContentEditable || /^(INPUT|TEXTAREA|SELECT)$/.test(t.tagName) || t.closest('[role="tablist"], [role="slider"]'))) return;
    const page = pages().find((p) => !p.hidden);
    const a = page && page.querySelector(`.hd-pager a[rel="${e.key === 'ArrowLeft' ? 'prev' : 'next'}"]`);
    if (!a) return;
    e.preventDefault();
    show(a.dataset.pageLink, { top: true, push: true });
  });
  // a page with subpaths (Comments, 4 Dec 2026) also owns the addresses under its own: /comments/site/...
  const fromPath = () => {
    if (!routes) return null;
    const ids = Object.keys(routes), path = location.pathname;
    return ids.find((k) => routes[k].path === path)
      || ids.find((k) => routes[k].subpaths && path.startsWith(`${routes[k].path}/`)) || null;
  };
  const fromHash = pageOf(location.hash.slice(1));
  if (routes) {
    // an old #page link (for example /#contact, or /#blood-sugar for a part of the dashboard) moves to the page's
    // own address; a link to something within a page keeps its #anchor
    const first = fromHash && fromHash !== 'dashboard' ? fromHash : (fromPath() || window.HD_PAGE || 'dashboard');
    const el = fromHash ? document.getElementById(location.hash.slice(1)) : null;
    const keep = el && el.id !== first && !el.matches('.hd-section') ? location.hash : '';
    show(first, { link: first !== (fromPath() || window.HD_PAGE) || location.hash !== keep, hash: keep, redraw: false });
    setMeta(first);
    window.addEventListener('popstate', () => {
      const id = fromPath() || pageOf(location.hash.slice(1)) || 'dashboard';
      setMeta(id); // first, so a page that draws itself can give a more exact title
      show(id, { link: false, top: true });
    });
  } else {
    show(fromHash || 'dashboard', { link: false });
  }
  // The chart range selector was removed (17 Nov 2026): charts always show the last three years.
  if (dash.params().range && dash.params().range !== '3y') dash.setParams({ range: '3y' });
})();

// The page title's figures: weight lost from the peak, in kg and lb, and the months it took.
dash.calc('headline', {
  title: 'Title: weight lost and how long it took',
  description: 'Kilograms lost from the heaviest Withings Scale reading since the story starts (1 November 2023) to the latest reading (as in the weight figures), the same in pounds (1 kg = 2.20462 lb), and the whole calendar months between those two readings.',
  inputs: ['withings', 'period'],
  fn: (withings, period) => {
    const p = period[0];
    if (!p) return [];
    const rows = withings.filter((r) => r.weight_kg !== null && r.weight_kg !== '').map((r) => ({ date: r.date, w: +r.weight_kg }))
      .sort((a, b) => d3.ascending(a.date, b.date));
    const win = rows.filter((r) => r.date >= p.story_start);
    if (!win.length) return [];
    const peak = win.reduce((a, b) => (b.w > a.w ? b : a));
    const last = rows[rows.length - 1];
    const kg = peak.w - last.w;
    const [y1, m1, d1] = peak.date.split('-').map(Number), [y2, m2, d2] = last.date.split('-').map(Number);
    const months = (y2 - y1) * 12 + (m2 - m1) - (d2 < d1 ? 1 : 0);
    return [{ kg: Math.round(kg * 10) / 10, lb: Math.round(kg * 2.20462 * 10) / 10, months, peak_date: peak.date, last_date: last.date }];
  },
});
