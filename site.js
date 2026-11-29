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
