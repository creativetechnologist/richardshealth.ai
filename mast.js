/* Masthead photos: each frame takes its picture from the mast_photos dataset (base64 JPEG text). */
dash.draw('mast-photo', (el) => {
  const d = dash.data('mast_photos');
  const row = d.status === 'ok' && Array.isArray(d.data) ? d.data.find((r) => String(r.year) === el.dataset.photo) : null;
  const b64 = row && typeof row.jpeg_base64 === 'string' && /^[A-Za-z0-9+/=]+$/.test(row.jpeg_base64) ? row.jpeg_base64 : null;
  el.style.backgroundImage = b64 ? 'url("data:image/jpeg;base64,' + b64 + '")' : '';
  el.classList.toggle('is-loaded', !!b64);
});
