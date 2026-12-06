/* Pages: the dashboard and the extra pages are sections of this one page. The left-hand menu shows one at a time.
   Where the page shell gives routes (window.HD_ROUTES, 4 Dec 2026), each page has its own address, title and
   description, and Back and Forward work. Without them the page falls back to #page links. */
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
  const go = (id, push) => {
    const r = routes[id];
    if (location.pathname !== r.path || location.hash) {
      try { history[push ? 'pushState' : 'replaceState']({ hdPage: id }, '', r.path); } catch (e) { /* ignore */ }
    }
    setMeta(id);
  };
  const pages = () => [...document.querySelectorAll('.hd-page')];
  const pageOf = (id) => {
    const el = id ? document.getElementById(id) : null;
    const p = el ? el.closest('.hd-page') : null;
    return p ? p.id : null;
  };
  const show = (id, opts = {}) => {
    const list = pages();
    if (!list.some((p) => p.id === id)) return;
    list.forEach((p) => { p.hidden = p.id !== id; });
    document.querySelectorAll('.hd-side__page[data-page-link]').forEach((a) => {
      if (a.dataset.pageLink === id) a.setAttribute('aria-current', 'page');
      else a.removeAttribute('aria-current');
    });
    document.querySelectorAll('[data-only-page]').forEach((el) => { el.hidden = el.dataset.onlyPage !== id; });
    document.querySelectorAll('[data-not-page]').forEach((el) => { el.hidden = el.dataset.notPage === id; });
    if (opts.link !== false) {
      if (routes && routes[id]) go(id, opts.push);
      else dash.setLink(id);
    }
    // Figures and photos on a page that was hidden are drawn again once it shows (22 Nov 2026).
    if (id !== 'dashboard') requestAnimationFrame(() => ['v', 'mast-photo'].forEach((n) => { try { dash.draw(n); } catch (err) { /* nothing to draw */ } }));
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
  // A dashboard section link opens the dashboard first, so the existing scroll handler can reach the section.
  const side = document.querySelector('.hd-side');
  if (side) side.addEventListener('click', (e) => {
    const a = e.target.closest('.hd-side__sub a');
    if (!a) return;
    const p = pageOf(a.getAttribute('href').slice(1));
    if (!p) return;
    // from another page (/comments/account, say), the address moves to the dashboard's own first (6 Dec 2026)
    if (routes && routes[p] && location.pathname !== routes[p].path) {
      try { history.pushState({ hdPage: p }, '', routes[p].path); } catch (err) { /* ignore */ }
      setMeta(p);
    }
    show(p, { link: false });
  }, true);
  // a page with subpaths (Comments, 4 Dec 2026) also owns the addresses under its own: /comments/site/...
  const fromPath = () => {
    if (!routes) return null;
    const ids = Object.keys(routes), path = location.pathname;
    return ids.find((k) => routes[k].path === path)
      || ids.find((k) => routes[k].subpaths && path.startsWith(`${routes[k].path}/`)) || null;
  };
  const fromHash = pageOf(location.hash.slice(1));
  if (routes) {
    // an old #page link (for example /#contact) moves to the page's own address
    const first = fromHash && fromHash !== 'dashboard' ? fromHash : (fromPath() || window.HD_PAGE || 'dashboard');
    show(first, { link: first !== (fromPath() || window.HD_PAGE) });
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
