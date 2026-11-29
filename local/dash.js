/* Local stand-in for the dashboard's `dash` runtime, so the page code can run on your Mac.
   It loads each dataset from /data/<id>.<csv|json>, runs the calculations (dash.calc), and draws every
   element marked data-draw. It is an approximation: the live dashboard's Sources panel, comments and
   themes are not here. Not used by the live site. */
(function () {
  'use strict';

  // Every dataset the page reads, and its format. serve.py decides which file on disk each one comes from.
  const DATASETS = {
    withings: 'csv', activity: 'csv', heart: 'csv', sleep: 'csv', workouts: 'csv', home_bp: 'csv',
    freshness: 'csv', med_list: 'csv', med_orders: 'csv', med_photos: 'csv', mast_photos: 'csv',
    nhs_results: 'csv', nhs_medicines: 'csv', nhs_conditions: 'csv', nhs_events: 'csv', brand_fonts: 'json',
  };

  const sources = {};   // id -> {status, data, message}
  const calcs = {};     // id -> {inputs, fn, title, description}
  const calcCache = {}; // id -> result of dash.data for a calc, cleared on every change
  const draws = {};     // name -> fn or {mount, update, unmount}
  const ctxs = new WeakMap();
  const onDataFns = [];
  let params = {};
  let started = false;

  const parseCsv = (text) => {
    const rows = d3.csvParse(text, (r) => {
      for (const k in r) if (r[k] === '') r[k] = null; // the dashboard reads an empty cell as null
      return r;
    });
    return rows;
  };

  const load = (id) => {
    const fmt = DATASETS[id];
    sources[id] = { status: 'loading', data: [], message: null };
    fetch(`data/${id}.${fmt}`, { cache: 'no-store' })
      .then((res) => { if (!res.ok) throw new Error(`data/${id}.${fmt}: HTTP ${res.status}`); return res.text(); })
      .then((text) => {
        const data = fmt === 'json' ? JSON.parse(text) : parseCsv(text);
        sources[id] = { status: 'ok', data, message: null };
      })
      .catch((err) => {
        console.warn('[local dash]', err.message);
        sources[id] = { status: 'error', data: [], message: err.message };
      })
      .finally(changed);
  };

  const result = (status, data, message) => ({ status, data, message: message || null, refreshing: false, truncated: false, meta: null, columns: data && data.columns ? data.columns : (Array.isArray(data) && data[0] && typeof data[0] === 'object' ? Object.keys(data[0]) : []) });

  const calcData = (id) => {
    if (calcCache[id]) return calcCache[id];
    const c = calcs[id];
    let st = 'ok';
    const ins = c.inputs.map((i) => {
      const d = dash.data(i);
      if (d.status === 'loading') st = st === 'ok' ? 'loading' : st;
      else if (d.status !== 'ok') st = 'error';
      return d.data;
    });
    let out;
    if (st !== 'ok') out = result(st, null);
    else {
      try { out = result('ok', c.fn(...ins)); }
      catch (err) { console.error(`[local dash] calc ${id}:`, err); out = result('error', null, err.message); }
    }
    calcCache[id] = out;
    return out;
  };

  const drawOne = (name, el) => {
    const d = draws[name];
    if (!d) return;
    try {
      if (typeof d === 'function') { d(el); return; }
      let ctx = ctxs.get(el);
      if (ctx === undefined) { ctx = d.mount ? d.mount(el) : null; ctxs.set(el, ctx); }
      if (d.update) d.update(el, ctx);
    } catch (err) { console.error(`[local dash] draw ${name}:`, err, el); }
  };
  const drawName = (name) => document.querySelectorAll(`[data-draw="${name}"]`).forEach((el) => drawOne(name, el));
  const drawAll = () => Object.keys(draws).forEach(drawName);

  let pending = false;
  function changed() {
    if (!started || pending) return;
    pending = true;
    requestAnimationFrame(() => {
      pending = false;
      for (const k in calcCache) delete calcCache[k];
      onDataFns.forEach((fn) => { try { fn(); } catch (err) { console.error('[local dash] onData:', err); } });
      drawAll();
    });
  }

  const dash = {
    data(id) {
      if (calcs[id]) return calcData(id);
      if (!(id in DATASETS)) return result('missing', []);
      if (!sources[id]) load(id);
      const s = sources[id];
      return result(s.status, s.data, s.message);
    },
    calc(id, def) { calcs[id] = def; },
    loader() { /* not used by this page */ },
    draw(name, fn) {
      if (fn === undefined) { drawName(name); return; }
      draws[name] = fn;
    },
    onData(fn) { onDataFns.push(fn); if (started) fn(); },
    params() { return { ...params }; },
    setParams(p) { params = { ...params, ...p }; changed(); },
    resetParams() { params = {}; changed(); },
    setLink(id) { try { history.replaceState(null, '', `#${id}`); } catch (e) { /* ignore */ } },
    refresh(id) { if (id in DATASETS) load(id); },
    colors: ['#7013ba', '#228cdb', '#e05a2b', '#13917a', '#a370e6', '#2f2d2e'],
    // called by preview.html once the page and every script are in place
    _start() {
      started = true;
      Object.keys(DATASETS).forEach((id) => { if (!sources[id]) load(id); });
      changed();
      let t;
      window.addEventListener('resize', () => { clearTimeout(t); t = setTimeout(changed, 150); });
    },
  };
  window.dash = dash;
})();
