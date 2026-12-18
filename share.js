/* Share buttons: copy the site link, and the phone's own share sheet where the browser has one.
   The social links themselves are plain links in index.html. */
(() => {
  const SHARE_URL = 'https://richardshealth.ai';
  const SHARE_TITLE = "Richard's Health: weight loss and type 2 diabetes, in data";
  const SHARE_TEXT = 'At my heaviest I weighed 143.8 kg and had type 2 diabetes. Now I’m off the diabetes tablets, and every number is public: three years of my own data from Withings Scale, Oura Ring, iPhone and NHS record.';

  const flash = (bar, sel, ms) => {
    bar.querySelectorAll(sel).forEach((el) => {
      el.hidden = false;
      if (ms) setTimeout(() => { el.hidden = true; }, ms);
    });
  };

  document.querySelectorAll('[data-share-copy]').forEach((btn) => btn.addEventListener('click', () => {
    const bar = btn.closest('.hd-share') || document;
    const fallback = () => flash(bar, '[data-share-fallback]');
    try {
      if (navigator.clipboard && navigator.clipboard.writeText) {
        navigator.clipboard.writeText(SHARE_URL).then(() => flash(bar, '[data-share-ok]', 2000), fallback);
      } else fallback();
    } catch (e) { fallback(); }
  }));

  const canShare = typeof navigator !== 'undefined' && typeof navigator.share === 'function';
  document.querySelectorAll('[data-share-native]').forEach((btn) => {
    btn.hidden = !canShare;
    btn.addEventListener('click', () => {
      try { navigator.share({ title: SHARE_TITLE, text: SHARE_TEXT, url: SHARE_URL }).catch(() => {}); } catch (e) { /* closed or not allowed */ }
    });
  });
})();

// Follow buttons (18 Dec 2026): each click goes to Google Tag Manager as a follow_click event with the network's
// name (instagram, x, bluesky), so Analytics can show who follows from the site. Nothing is sent when cookies are off.
document.addEventListener('click', (e) => {
  const a = e.target.closest('a[data-follow]');
  if (!a) return;
  (window.dataLayer = window.dataLayer || []).push({ event: 'follow_click', follow_network: a.dataset.follow, page_path: location.pathname });
});
