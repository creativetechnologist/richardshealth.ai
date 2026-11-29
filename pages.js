/* Pages: the dashboard and the extra pages are sections of this one page. The left-hand menu shows one at a time. */
(() => {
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
    if (opts.link !== false) dash.setLink(id);
    // Figures and photos on a page that was hidden are drawn again once it shows (22 Nov 2026).
    if (id !== 'dashboard') requestAnimationFrame(() => ['v', 'mast-photo'].forEach((n) => { try { dash.draw(n); } catch (err) { /* nothing to draw */ } }));
    if (opts.top) {
      const root = document.getElementById('hd');
      if (root) root.scrollIntoView({ block: 'start' });
    }
  };
  document.querySelectorAll('[data-page-link]').forEach((a) => a.addEventListener('click', (e) => {
    e.preventDefault();
    show(a.dataset.pageLink, { top: true });
  }));
  // A dashboard section link opens the dashboard first, so the existing scroll handler can reach the section.
  const side = document.querySelector('.hd-side');
  if (side) side.addEventListener('click', (e) => {
    const a = e.target.closest('.hd-side__sub a');
    if (!a) return;
    const p = pageOf(a.getAttribute('href').slice(1));
    if (p) show(p, { link: false });
  }, true);
  show(pageOf(location.hash.slice(1)) || 'dashboard', { link: false });
  // The chart range selector was removed (17 Nov 2026): charts always show the last three years.
  if (dash.params().range && dash.params().range !== '3y') dash.setParams({ range: '3y' });
})();

// The page title's figures: weight lost from the peak, in kg and lb, and the months it took.
dash.calc('headline', {
  title: 'Title: weight lost and how long it took',
  description: 'Kilograms lost from the heaviest scale reading since the story starts (1 November 2023) to the latest reading (as in the weight figures), the same in pounds (1 kg = 2.20462 lb), and the whole calendar months between those two readings.',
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
