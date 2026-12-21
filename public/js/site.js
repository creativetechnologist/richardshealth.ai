/* Site pages (22 Nov 2026): the figures on How this was built, and the copy buttons on Make your own. */

dash.calc('site_stats', {
  title: 'How this was built: the data at a glance',
  description: 'How many sources the dashboard reads, and the rows of health data they hold in total, from the "What each source covers" table.',
  inputs: ['coverage'],
  fn: (coverage) => (coverage.length ? [{ sources: coverage.length, rows: d3.sum(coverage, (r) => +r.rows || 0) }] : []),
});

// Copy a starter prompt. The words come from the page itself, so an edit to a prompt is what gets copied.
document.querySelectorAll('[data-prompt-copy]').forEach((btn) => btn.addEventListener('click', () => {
  const box = btn.closest('.hd-prompt');
  const text = box ? box.querySelector('.hd-prompt__text') : null;
  const ok = btn.querySelector('[data-prompt-ok]');
  if (!text || !navigator.clipboard || !navigator.clipboard.writeText) return;
  navigator.clipboard.writeText(text.textContent.trim()).then(() => {
    if (!ok) return;
    ok.hidden = false;
    setTimeout(() => { ok.hidden = true; }, 1800);
  }, () => {});
}));

// Before and after (18 Dec 2026): each photo's weight at the time. A date takes the nearest Withings Scale reading
// within a month of it; "peak" is the heaviest reading and "now" the latest.
dash.draw('photo-weight', (el) => {
  const st = HD.status('withings');
  if (st !== 'ok') { el.textContent = '—'; return; }
  const got = dash.data('withings').data;
  const rows = (Array.isArray(got) ? got : []).filter((r) => r.weight_kg !== null && r.weight_kg !== '')
    .map((r) => ({ d: String(r.date).slice(0, 10), w: +r.weight_kg }));
  if (!rows.length) { el.textContent = '—'; return; }
  const at = el.dataset.at;
  let r;
  if (at === 'peak') r = rows.reduce((a, b) => (b.w > a.w ? b : a));
  else if (at === 'now') r = rows.reduce((a, b) => (b.d > a.d ? b : a));
  else {
    const t = Date.parse(at);
    const gap = (x) => Math.abs(Date.parse(x.d) - t);
    r = rows.reduce((a, b) => (gap(b) < gap(a) ? b : a));
    if (gap(r) > 31 * 864e5) { el.textContent = 'no scale reading from then'; return; }
  }
  el.textContent = `${r.w.toFixed(1)} kg on ${HD.fDay(HD.date(r.d))}`;
});
