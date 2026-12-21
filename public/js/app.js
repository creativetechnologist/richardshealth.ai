/* Richard's health dashboard: drawings and controls. */

// Fixed references, drawn wherever they show in words or charts
const REFS = { hba1c_normal: 42, hba1c_diabetes: 48, remission_months: 3, steps_goal: 10000, bmi_overweight: 25, bmi_obese: 30, bmi_obese2: 35, bmi_obese3: 40, sleep_goal: 7, bp_high_sys: 140, bp_high_dia: 90, non_hdl_target: 2.5 };
HD.REFS = REFS; // shared with bloods.js, so the blood tests are judged against the same targets
// A source name with its device or NHS App part linked to that source's own page (6 Dec 2026), for the tables
// of sources (status.js, and the About this data table below). The rest of the text stays plain.
HD.sourceLinks = (text) => {
  const pages = [['Withings Scale', 'withings-scale'], ['Oura Ring', 'oura-ring'], ['NHS App', 'nhs-app-and-website']];
  const frag = document.createDocumentFragment();
  let rest = String(text || '');
  while (rest) {
    const hits = pages.map(([name, id]) => ({ name, id, at: rest.indexOf(name) })).filter((h) => h.at >= 0);
    if (!hits.length) { frag.append(rest); break; }
    const h = hits.reduce((a, b) => (b.at < a.at ? b : a));
    if (h.at) frag.append(rest.slice(0, h.at));
    const a = document.createElement('a');
    a.className = 'hd-link';
    a.dataset.pageLink = h.id;
    a.href = (window.HD_ROUTES && window.HD_ROUTES[h.id] && window.HD_ROUTES[h.id].path) || `#${h.id}`;
    a.textContent = h.name;
    frag.append(a);
    rest = rest.slice(h.at + h.name.length);
  }
  return frag;
};

// ======================= Shared helpers for drawings =======================

const ready = (...ids) => HD.status(...ids);
const rowsOf = (id) => (Array.isArray(dash.data(id).data) ? dash.data(id).data : []);
// the NHS record's diabetes medicines plus Mounjaro (see HD.glucoseMeds in calcs.js, 18 Dec 2026)
const glucoseRows = () => HD.glucoseMeds(rowsOf('nhs_medicines'), rowsOf('med_list'));
const periodRow = () => rowsOf('period')[0];
// The masthead chart and the headline sparklines start where the story starts (or three years back, if that is earlier),
// so the peak weight they mark never slides out of view.
const storyFrom = (p) => (p.story_start && p.story_start < p.start_3y ? p.story_start : p.start_3y);
const whereMatch = (row, where) => where.split('&').every((pair) => {
  const [k, v] = pair.split('=').map(decodeURIComponent);
  return String(row[k]) === v;
});
const bmiBands = (h2) => [
  { y0: -1e9, y1: REFS.bmi_overweight * h2, cls: 'hd-band--ok', label: 'Healthy' },
  { y0: REFS.bmi_overweight * h2, y1: REFS.bmi_obese * h2, cls: 'hd-band--g1', label: 'Overweight' },
  { y0: REFS.bmi_obese * h2, y1: REFS.bmi_obese2 * h2, cls: 'hd-band--g2', label: 'Obese I' },
  { y0: REFS.bmi_obese2 * h2, y1: REFS.bmi_obese3 * h2, cls: 'hd-band--g3', label: 'Obese II' },
  { y0: REFS.bmi_obese3 * h2, y1: 1e9, cls: 'hd-band--g4', label: 'Obese III' },
];
const bmiClass = (b) => (b < 18.5 ? 'Underweight' : b < REFS.bmi_overweight ? 'Healthy weight' : b < REFS.bmi_obese ? 'Overweight' : b < REFS.bmi_obese2 ? 'Obese (class I)' : b < REFS.bmi_obese3 ? 'Obese (class II)' : 'Obese (class III)');
const monthPts = (rows, key, x) => rows.filter((r) => r[key] !== null && r[key] !== undefined)
  .map((r) => ({ d: d3.utcDay.offset(HD.date(r.month), 14), v: +r[key], r })).filter((p) => !x || (p.d >= x[0] && p.d <= x[1]));
const chartDraw = (name, update) => dash.draw(name, { mount: (el) => HD.mount(el), update, unmount: (el, c) => c.destroy() });
const diabetesStops = (meds) => {
  const byName = d3.group(meds, (m) => m.medicine);
  return [...byName].map(([name, rows]) => {
    const later = rows.some((r) => !r.end);
    const end = d3.max(rows, (r) => r.end);
    return later || !end ? null : { d: HD.date(end), label: name.split(' (')[0] };
  }).filter(Boolean);
};

// ======================= Words, numbers and references =======================

dash.draw('v', (el) => {
  const s = dash.data(el.dataset.source);
  if (s.status === 'loading') { el.classList.add('dash-skeleton'); return; }
  el.classList.remove('dash-skeleton');
  if (s.status !== 'ok' || !Array.isArray(s.data)) { el.textContent = '—'; return; }
  const row = el.dataset.where ? s.data.find((r) => whereMatch(r, el.dataset.where)) : s.data[+(el.dataset.row || 0)];
  const v = row ? row[el.dataset.field] : null;
  el.textContent = HD.fmt(v, el.dataset.fmt || 'text');
});

dash.draw('ref', (el) => {
  const v = REFS[el.dataset.ref];
  // data-fmt="eag": an HbA1c reference as the average blood sugar it works out to, in mmol/L (HD.eag)
  el.textContent = v === undefined ? '—' : el.dataset.fmt === 'eag' ? HD.f1(HD.eag(v)) : d3.format(',')(v);
});

// change chips: arrow from the direction, colour from whether that direction is good
dash.onData(() => {
  document.querySelectorAll('[data-tone-src]').forEach((el) => {
    const s = dash.data(el.dataset.toneSrc);
    const row = s.status === 'ok' && Array.isArray(s.data) ? s.data.find((r) => whereMatch(r, el.dataset.toneWhere)) : null;
    const dir = row ? row.delta_dir : null;
    const good = dir === 'up' || dir === 'down' ? dir === el.dataset.better : null;
    el.classList.toggle('is-down', dir === 'down');
    el.classList.toggle('is-up', dir === 'up');
    el.classList.toggle('is-good', good === true);
    el.classList.toggle('is-bad', good === false);
  });
  const prm = dash.params();
  document.querySelectorAll('.hd-chip[data-range]').forEach((b) => b.setAttribute('aria-pressed', String(b.dataset.range === (prm.range || '3y'))));
  document.querySelectorAll('[data-act]').forEach((b) => b.setAttribute('aria-pressed', String(b.dataset.act === (prm.act || 'steps'))));
  document.querySelectorAll('.hd-filter [data-cat]').forEach((b) => b.setAttribute('aria-pressed', String(b.dataset.cat === (prm.mcat || 'key'))));
  const root = document.getElementById('hd');
  if (root && dash.colors) dash.colors.slice(0, 6).forEach((c, i) => root.style.setProperty(`--hd-c${i + 1}`, c));
});

// controls
document.querySelectorAll('.hd-chip[data-range]').forEach((b) => b.addEventListener('click', () => dash.setParams({ range: b.dataset.range })));
document.querySelectorAll('[data-act]').forEach((b) => b.addEventListener('click', () => dash.setParams({ act: b.dataset.act })));
document.querySelectorAll('.hd-filter [data-cat]').forEach((b) => b.addEventListener('click', () => dash.setParams({ mcat: b.dataset.cat })));
// The menu's dashboard links became page links on 18 Dec 2026 (each part of the dashboard is its own page), so the
// scroll-and-highlight handlers that were here are gone: pages.js marks the page that's showing.
if (location.hash) {
  const t = document.getElementById(location.hash.slice(1));
  if (t) setTimeout(() => t.scrollIntoView({ block: 'start' }), 400);
}

// ======================= Sparklines in the headline cards =======================

dash.draw('spark', (el) => {
  const kind = el.dataset.spark;
  const ids = el.dataset.source.split(' ');
  if (ready(...ids) !== 'ok' || !periodRow()) { el.replaceChildren(); return; }
  const p = periodRow();
  const x = [HD.date(storyFrom(p)), HD.date(p.asof)];
  const inX = (pt) => pt.d >= x[0] && pt.d <= x[1];
  let pts = [], step = false;
  if (kind === 'bmi') pts = rowsOf('withings').filter((r) => r.bmi !== null && r.bmi !== '').map((r) => ({ d: HD.date(r.date), v: +r.bmi })).filter(inX);
  if (kind === 'body_fat') pts = monthPts(rowsOf('body_monthly'), 'body_fat_pct', x);
  if (kind === 'hba1c') pts = rowsOf('nhs_results').filter((r) => r.marker === 'HbA1c').map((r) => ({ d: HD.date(r.date), v: +r.value })).filter(inX);
  if (kind === 'bp') pts = rowsOf('nhs_results').filter((r) => r.marker === 'Blood pressure' && r.setting === 'Clinic').map((r) => ({ d: HD.date(r.date), v: +r.value })).filter(inX);
  if (kind === 'steps') pts = monthPts(rowsOf('activity_monthly'), 'steps', x);
  if (kind === 'distance') pts = monthPts(rowsOf('activity_monthly'), 'distance_km', x);
  if (kind === 'meds') {
    const diab = glucoseRows();
    const count = (iso) => new Set(diab.filter((m) => (!m.start || m.start <= iso) && (!m.end || m.end > iso)).map((m) => m.medicine)).size;
    pts = d3.utcWeek.range(x[0], x[1]).map((d) => ({ d, v: count(d3.utcFormat('%Y-%m-%d')(d)) }));
    pts.push({ d: x[1], v: count(p.asof) });
    step = true;
  }
  HD.spark(el, pts, { x, step, color: HD.color(0) });
});

// ======================= Hero chart =======================

chartDraw('hero-chart', (el, c) => {
  if (!HD.ready(el, c, ready('withings', 'body_kpis', 'period'))) return;
  const p = periodRow(), k = HD.byMetric(rowsOf('body_kpis'));
  if (!p || !k.height) return HD.message(c, 'No Withings Scale readings yet');
  const from = storyFrom(p);
  const x = [HD.date(from), d3.utcDay.offset(HD.date(p.asof), 1)];
  const pts = rowsOf('withings').filter((r) => r.date >= from && r.weight_kg !== null && r.weight_kg !== '')
    .map((r) => ({ d: HD.date(r.date), v: +r.weight_kg, bmi: HD.num(r.bmi) }));
  if (!pts.length) return HD.message(c, 'No Withings Scale readings yet');
  const ext = d3.extent(pts, (q) => q.v);
  const peak = pts.reduce((a, b) => (b.v > a.v ? b : a)), last = pts[pts.length - 1];
  const color = 'var(--hd-mast-line)';
  HD.line(c, {
    label: `Weight from every Withings Scale reading since ${HD.fMonthLong(HD.date(from))}, with BMI bands`,
    animate: true, height: (w) => Math.max(180, Math.min(240, w * 0.44)), x, y: [ext[0] - 6, ext[1] + 6], yNice: false, yAxis: false, left: 0, right: 2,
    bands: bmiBands(k.height.now ** 2), bandLabels: 'left',
    series: [{ id: 'w', label: 'Weight', type: 'line', points: pts, color, width: 2.25, fmt: (v) => `${HD.f1(v)} kg` }],
    labels: [{ d: peak.d, v: peak.v, text: `${HD.f1(peak.v)} kg`, pos: 'right', dot: true, color }, { d: last.d, v: last.v, text: `${HD.f1(last.v)} kg`, pos: 'left', dot: 'square', color: 'var(--hd-mast-accent)' }],
    tip: (near, best) => ({ title: HD.fDay(best.p.d), rows: [{ label: 'Weight', value: `${HD.f1(best.p.v)} kg`, color }, best.p.bmi ? { label: 'BMI', value: `${HD.f1(best.p.bmi)}, ${bmiClass(best.p.bmi).toLowerCase()}` } : null] }),
  });
});

// ======================= Body =======================

chartDraw('weight-chart', (el, c) => {
  if (!HD.ready(el, c, ready('withings', 'body_kpis', 'nhs_medicines', 'med_list', 'period'))) return;
  const p = periodRow(), k = HD.byMetric(rowsOf('body_kpis'));
  if (!p || !k.height) return HD.message(c, 'No Withings Scale readings yet');
  const x = HD.domain(p);
  const pts = rowsOf('withings').filter((r) => r.weight_kg !== null && r.weight_kg !== '')
    .map((r) => ({ d: HD.date(r.date), v: +r.weight_kg, bmi: HD.num(r.bmi), bf: HD.num(r.body_fat_pct) })).filter((q) => q.d >= x[0] && q.d <= x[1]);
  if (!pts.length) return HD.message(c, 'No Withings Scale readings in this range');
  const ext = d3.extent(pts, (q) => q.v);
  const peak = pts.reduce((a, b) => (b.v > a.v ? b : a)), last = pts[pts.length - 1];
  // "Peak" only when the highest point in view is the story's peak, not just the highest of the last three years
  const isPeak = !!k.weight && HD.fDay(peak.d) === k.weight.base_date;
  const color = HD.color(0);
  HD.line(c, {
    label: 'Weight from every Withings Scale reading, with BMI class bands and the dates diabetes medicines stopped',
    height: (w) => (w < 520 ? 300 : 380), x, y: [ext[0] - 4, ext[1] + 4], yTicks: 6, yFormat: (v) => `${v} kg`,
    bands: bmiBands(k.height.now ** 2), bandLabels: 'outside',
    vlines: diabetesStops(glucoseRows()),
    series: [{ id: 'w', label: 'Weight', type: 'line', points: pts, color, width: 2, breakGap: 50 * 864e5, dots: pts.length > 160 ? 2 : 2.75, fmt: (v) => `${HD.f1(v)} kg` }],
    labels: [{ d: peak.d, v: peak.v, text: `${isPeak ? 'Peak ' : ''}${HD.f1(peak.v)} kg`, pos: 'right', dot: true, color }, { d: last.d, v: last.v, text: `${HD.f1(last.v)} kg`, pos: 'below', dot: true, color }],
    tip: (near, best) => ({
      title: HD.fDay(best.p.d),
      rows: [{ label: 'Weight', value: `${HD.f1(best.p.v)} kg`, color }, best.p.bmi ? { label: 'BMI', value: HD.f1(best.p.bmi) } : null, best.p.bf ? { label: 'Body fat', value: `${HD.f1(best.p.bf)}%` } : null],
      note: best.p.bmi ? bmiClass(best.p.bmi) : null,
    }),
  });
});

chartDraw('comp-chart', (el, c) => {
  if (!HD.ready(el, c, ready('body_monthly', 'period'))) return;
  const p = periodRow();
  if (!p) return;
  const x = HD.domain(p);
  const rows = rowsOf('body_monthly');
  const fat = monthPts(rows, 'fat_kg', x), lean = monthPts(rows, 'lean_kg', x);
  if (!fat.length) return HD.message(c, 'No body-fat readings in this range');
  const all = [...fat, ...lean];
  HD.line(c, {
    label: 'Monthly average fat mass and lean mass in kilograms',
    height: (w) => (w < 520 ? 240 : 270), x, y: [0, d3.max(all, (q) => q.v) * 1.08], yFormat: (v) => `${v} kg`,
    series: [
      { id: 'fat', label: 'Fat mass', type: 'line', points: fat, color: HD.color(0), dots: 3.5, gap: 20 * 864e5, breakGap: 75 * 864e5, end: (q) => `Fat ${HD.f1(q.v)}`, fmt: (v) => `${HD.f1(v)} kg` },
      { id: 'lean', label: 'Lean mass', type: 'line', points: lean, color: HD.color(1), dots: 3.5, gap: 20 * 864e5, breakGap: 75 * 864e5, end: (q) => `Lean ${HD.f1(q.v)}`, fmt: (v) => `${HD.f1(v)} kg` },
    ],
    tip: (near, best) => ({
      title: HD.fMonthLong(best.p.r ? HD.date(best.p.r.month) : best.p.d),
      rows: near.map((h) => ({ label: h.s.label, value: h.s.fmt(h.p.v), color: h.s.color })).concat(best.p.r ? [{ label: 'Body fat', value: `${HD.f1(best.p.r.body_fat_pct)}%` }] : []),
      note: best.p.r ? `${best.p.r.readings} Withings Scale reading${best.p.r.readings === 1 ? '' : 's'} that month` : null,
    }),
  });
});

dash.draw('comp-bars', (el) => {
  if (ready('body_kpis') !== 'ok') { el.replaceChildren(); return; }
  const k = HD.byMetric(rowsOf('body_kpis'));
  if (!k.fat_mass || !k.lean_mass) { el.replaceChildren(); return; }
  const rows = [
    { label: k.fat_mass.base_label, fat: k.fat_mass.base, lean: k.lean_mass.base },
    { label: k.fat_mass.now_label, fat: k.fat_mass.now, lean: k.lean_mass.now },
  ];
  const max = d3.max(rows, (r) => r.fat + r.lean);
  el.replaceChildren(...rows.map((r) => {
    const wrap = document.createElement('div');
    wrap.className = 'hd-cb';
    const key = document.createElement('div');
    key.className = 'hd-cb__k';
    const a = document.createElement('span'); a.textContent = r.label;
    const b = document.createElement('span'); b.textContent = `${HD.f1(r.fat + r.lean)} kg`;
    key.append(a, b);
    const bar = document.createElement('div');
    bar.className = 'hd-cb__bar';
    [['Fat', r.fat, 0], ['Lean', r.lean, 1]].forEach(([name, v, ci]) => {
      const seg = document.createElement('div');
      seg.className = 'hd-cb__seg';
      seg.style.flex = `0 0 calc(${(v / max) * 100}% - 1px)`;
      seg.style.background = HD.color(ci);
      seg.textContent = v / max < 0.2 ? HD.f1(v) : `${name} ${HD.f1(v)}`;
      seg.title = `${name} mass ${HD.f1(v)} kg`;
      bar.append(seg);
    });
    wrap.append(key, bar);
    return wrap;
  }));
});

// ======================= Blood sugar =======================

const MED_ORDER = ['Metformin', 'Trulicity (dulaglutide)', 'Empagliflozin', 'Mounjaro', 'Atorvastatin', 'Amitriptyline'];
const PURPOSE_COLOR = { 'Type 2 diabetes': 0, 'Weight loss (it also lowers blood sugar)': 0, Cholesterol: 1, 'Nerve pain in feet': 2 };

chartDraw('sugar-chart', (el, c) => {
  if (!HD.ready(el, c, ready('nhs_results', 'nhs_medicines', 'med_list', 'period'))) return;
  const p = periodRow();
  if (!p) return;
  const x = HD.domain(p, { min: '2023-06-01' });
  const pts = rowsOf('nhs_results').filter((r) => r.marker === 'HbA1c' && r.value !== null).map((r) => ({ d: HD.date(r.date), v: +r.value, note: r.note }))
    .sort((a, b) => a.d - b.d).filter((q) => q.d >= x[0] && q.d <= x[1]);
  const meds = [...rowsOf('nhs_medicines'), ...glucoseRows().filter((m) => m.own)];
  const names = [...new Set(meds.map((m) => m.medicine))].sort((a, b) => (MED_ORDER.indexOf(a) + 99) % 99 - (MED_ORDER.indexOf(b) + 99) % 99);
  const shortDose = (s) => s.replace('twice daily', '×2 a day').replace('once daily', 'once a day').replace(' weekly injection', ' weekly').replace('nightly', 'at night');
  const rows = names.map((name) => {
    const segs = meds.filter((m) => m.medicine === name).sort((a, b) => d3.ascending(a.start || '', b.start || ''));
    const open = segs.some((s) => !s.end);
    const lastEnd = d3.max(segs, (s) => s.end);
    return {
      label: name,
      stopped: open || !lastEnd ? null : HD.date(lastEnd),
      segments: segs.map((s) => ({
        d0: s.start ? HD.date(s.start) : x[0], d1: s.end ? HD.date(s.end) : x[1], color: HD.color(PURPOSE_COLOR[s.purpose] ?? 0),
        text: shortDose(s.dose), m: s,
      })),
    };
  }).filter((r) => r.segments.some((s) => s.d1 > x[0] && s.d0 < x[1]));
  const lo = pts.length ? pts.reduce((a, b) => (b.v < a.v ? b : a)) : null;
  const color = HD.color(0);
  const labels = pts.length ? [pts[0], lo, pts[pts.length - 1]].filter((q, i, a) => q && a.indexOf(q) === i).map((q) => ({ d: q.d, v: q.v, text: String(q.v), pos: 'above' })) : [];
  HD.line(c, {
    label: 'HbA1c test results over time, above a timeline of medicines and doses',
    height: (w) => (w < 520 ? 220 : 250), x, y: [25, 66], yNice: false, yTickValues: [30, 40, 50, 60], yFormat: (v) => String(v),
    bands: [
      { y0: REFS.hba1c_diabetes, y1: 99, cls: 'hd-band--bad', label: 'Diabetes range' },
      { y0: REFS.hba1c_normal, y1: REFS.hba1c_diabetes, cls: 'hd-band--warn', label: 'Raised' },
      { y0: 0, y1: REFS.hba1c_normal, cls: 'hd-band--ok', label: 'Non-diabetic' },
    ],
    bandLabels: 'outside',
    series: [{ id: 'hba1c', label: 'HbA1c', type: 'line', points: pts, color, dots: 4.5, dotStroke: 2, fmt: (v) => `${v} mmol/mol (${HD.eagText(v)})` }],
    labels,
    tip: (near, best) => ({
      title: HD.fDay(best.p.d),
      rows: [{ label: 'HbA1c', value: `${best.p.v} mmol/mol`, color }, { label: 'Average blood sugar', value: HD.eagText(best.p.v) }],
      note: best.p.v < REFS.hba1c_normal ? 'Non-diabetic range' : best.p.v < REFS.hba1c_diabetes ? 'Raised, below the diabetes range' : 'Diabetes range',
    }),
    lanes: {
      title: 'Medicines',
      rowH: 34,
      rows,
      tip: (sg) => ({
        title: `${sg.m.medicine}, ${sg.m.dose}`,
        rows: [
          { label: 'For', value: sg.m.purpose },
          { label: 'From', value: sg.m.start ? (sg.m.start_month ? HD.fMonth : HD.fDay)(HD.date(sg.m.start)) : 'before records' },
          { label: 'To', value: sg.m.end ? (sg.m.end_month ? HD.fMonth : HD.fDay)(HD.date(sg.m.end)) : 'still taking' },
        ],
        note: [sg.m.start_note, sg.m.end_note].filter(Boolean).join('. ') || null,
      }),
    },
  });
});

// ======================= Heart and bloods =======================

chartDraw('bp-chart', (el, c) => {
  if (!HD.ready(el, c, ready('nhs_results', 'home_bp', 'period'))) return;
  const p = periodRow();
  if (!p) return;
  const x = HD.domain(p, { min: '2024-01-01' });
  const inX = (q) => q.d >= x[0] && q.d <= x[1];
  const nhs = rowsOf('nhs_results').filter((r) => r.marker === 'Blood pressure').map((r) => ({ d: HD.date(r.date), v: +r.value, v2: +r.value_2, setting: r.setting, note: r.note })).filter(inX);
  const home = rowsOf('home_bp').map((r) => ({ d: HD.date(r.date), v: +r.systolic, v2: +r.diastolic, setting: 'Home reading' })).filter(inX);
  if (!nhs.length && !home.length) return HD.message(c, 'No blood pressure readings in this range');
  const c1 = HD.color(0), c2 = HD.color(1);
  const hollow = (q) => q.setting === 'Home average';
  const big = (q) => (q.setting === 'Home reading' ? 2.25 : 4.5);
  const all = [...nhs, ...home];
  HD.line(c, {
    label: 'Clinic and home blood pressure readings over time',
    height: (w) => (w < 520 ? 250 : 270), x, y: [Math.min(60, d3.min(all, (q) => q.v2) - 5), Math.max(160, d3.max(all, (q) => q.v) + 5)], yTicks: 5,
    refs: [{ y: REFS.bp_high_sys, label: `High in clinic: ${REFS.bp_high_sys}/${REFS.bp_high_dia}` }, { y: REFS.bp_high_dia }],
    series: [
      { id: 'range', type: 'range', points: nhs, color: 'var(--color-fg-muted)', width: 1.5, opacity: 0.4 },
      { id: 'homesys', label: 'Systolic', type: 'dots', points: home, color: c1, dots: 2.25, opacity: 0.55, gap: 1 },
      { id: 'homedia', label: 'Diastolic', type: 'dots', points: home.map((q) => ({ ...q, v: q.v2 })), color: c2, dots: 2.25, opacity: 0.55, gap: 1 },
      { id: 'sys', label: 'Systolic', type: 'dots', points: nhs, color: c1, dots: big, hollow, dotStroke: 1.5, gap: 1 },
      { id: 'dia', label: 'Diastolic', type: 'dots', points: nhs.map((q) => ({ ...q, v: q.v2, v2: q.v })), color: c2, dots: big, hollow, dotStroke: 1.5, gap: 1 },
    ],
    tip: (near, best) => {
      const q = best.p;
      const sys = q.v2 > q.v ? q.v2 : q.v, dia = q.v2 > q.v ? q.v : q.v2;
      return { title: HD.fDay(q.d), rows: [{ label: 'Systolic', value: `${HD.f0(sys)}`, color: c1 }, { label: 'Diastolic', value: `${HD.f0(dia)}`, color: c2 }], note: [q.setting, q.note].filter(Boolean).join(', ') };
    },
  });
});

chartDraw('chol-chart', (el, c) => {
  if (!HD.ready(el, c, ready('nhs_results', 'nhs_medicines', 'period'))) return;
  const p = periodRow();
  if (!p) return;
  const x = HD.domain(p, { min: '2024-01-01' });
  const get = (m) => rowsOf('nhs_results').filter((r) => r.marker === m).map((r) => ({ d: HD.date(r.date), v: +r.value, note: r.note })).filter((q) => q.d >= x[0] && q.d <= x[1]).sort((a, b) => a.d - b.d);
  const total = get('Total cholesterol'), non = get('Non-HDL cholesterol'), hdl = get('HDL cholesterol');
  if (!total.length) return HD.message(c, 'No cholesterol tests in this range');
  const statin = rowsOf('nhs_medicines').filter((m) => m.medicine === 'Atorvastatin' && m.start).map((m) => ({ d: HD.date(m.start), label: `Statin ${m.dose.split(' ')[0]} mg` })).filter((v) => v.d > x[0]);
  const day = 864e5;
  HD.line(c, {
    label: 'Total, non-HDL and HDL cholesterol test results over time',
    height: (w) => (w < 520 ? 250 : 270), x, y: [0, 6], yTicks: 6,
    refs: [{ y: REFS.non_hdl_target, label: `Non-HDL target ${REFS.non_hdl_target}`, align: 'left' }],
    vlines: statin,
    series: [
      { id: 'total', label: 'Total', type: 'line', points: total, color: 'var(--color-fg-muted)', dots: 3.5, gap: day, end: (q) => `Total ${HD.f1(q.v)}`, fmt: (v) => `${HD.f1(v)} mmol/L` },
      { id: 'non', label: 'Non-HDL', type: 'line', points: non, color: HD.color(0), dots: 3.5, gap: day, end: (q) => `Non-HDL ${HD.f1(q.v)}`, fmt: (v) => `${HD.f1(v)} mmol/L` },
      { id: 'hdl', label: 'HDL', type: 'line', points: hdl, color: 'var(--color-fg-muted)', dash: '4 3', dots: 3.5, gap: day, end: (q) => `HDL ${HD.f2(q.v)}`, fmt: (v) => `${HD.f2(v)} mmol/L` },
    ],
  });
});

// ======================= Activity =======================

const ACT = {
  steps: { label: 'Steps a day', fmt: (v) => HD.f0(v), axis: (v) => d3.format('~s')(v) },
  distance_km: { label: 'Walking km a day', fmt: (v) => `${HD.f1(v)} km`, axis: (v) => `${v} km` },
  flights: { label: 'Floors a day', fmt: (v) => HD.f1(v), axis: (v) => String(v) },
};

chartDraw('activity-chart', (el, c) => {
  if (!HD.ready(el, c, ready('activity_monthly', 'period'))) return;
  const p = periodRow();
  if (!p) return;
  const key = ACT[dash.params().act] ? dash.params().act : 'steps';
  const spec = ACT[key];
  const x = HD.domain(p);
  const current = p.asof.slice(0, 7);
  const data = rowsOf('activity_monthly').map((r) => ({ d: HD.date(r.month), v: r[key], partial: r.month === current, r }));
  const ring = rowsOf('activity_monthly').find((r) => r.ring_days > 0);
  HD.bars(c, {
    label: `${spec.label}, monthly average`,
    height: (w) => (w < 520 ? 260 : 320), x, data, keys: [{ key: 'v', label: spec.label, color: HD.color(0) }], yFormat: spec.axis,
    refs: key === 'steps' ? [{ y: REFS.steps_goal, label: `${d3.format(',')(REFS.steps_goal)} a day` }] : [],
    vlines: key === 'steps' && ring ? [{ d: HD.date(ring.month), label: 'Oura Ring adds steps' }] : [],
    tip: (d) => ({
      title: HD.fMonthLong(d.d),
      rows: [{ label: spec.label, value: spec.fmt(d.v), color: HD.color(0) }, { label: 'Days with data', value: String(d.r.days) }],
      note: [d.partial ? 'Month to date' : null, key === 'steps' && d.r.ring_days ? 'Oura Ring adding steps' : null].filter(Boolean).join('. ') || null,
    }),
  });
});

chartDraw('workouts-chart', (el, c) => {
  if (!HD.ready(el, c, ready('workouts_monthly', 'period'))) return;
  const p = periodRow();
  if (!p) return;
  const rows = rowsOf('workouts_monthly');
  if (!rows.length) return HD.message(c, 'No workouts yet');
  const x = HD.domain(p, { min: `${rows[0].month}-01` });
  const current = p.asof.slice(0, 7);
  const keys = [
    { key: 'walk_h', label: 'Walks and hikes', color: HD.color(0) },
    { key: 'other_h', label: 'Other activity', color: HD.color(4) },
    { key: 'ride_swim_h', label: 'Cycling and swimming', color: HD.color(1) },
    { key: 'gym_h', label: 'Gym and cardio', color: HD.color(2) },
  ];
  HD.bars(c, {
    label: 'Workout hours per month, stacked by type',
    height: (w) => (w < 520 ? 230 : 250), x, keys, yFormat: (v) => `${v} h`,
    data: rows.map((r) => ({ ...r, d: HD.date(r.month), partial: r.month === current })),
    tip: (d) => ({
      title: HD.fMonthLong(d.d),
      rows: keys.filter((k) => d[k.key] > 0).map((k) => ({ label: k.label, value: `${HD.f1(d[k.key])} h`, color: k.color })).concat([{ label: 'Sessions', value: String(d.sessions) }, d.km ? { label: 'Distance', value: `${d.km} km` } : null]),
      note: d.partial ? 'Month to date' : null,
    }),
  });
});

dash.draw('mini-chart', {
  mount: (el) => HD.mount(el),
  update: (el, c) => {
    if (!HD.ready(el, c, ready('activity_monthly', 'period'))) return;
    const p = periodRow();
    if (!p) return;
    const key = el.dataset.mini;
    const x = HD.domain(p);
    const pts = monthPts(rowsOf('activity_monthly'), key, x);
    if (pts.length < 2) return HD.message(c, 'Not enough data in this range');
    const ext = d3.extent(pts, (q) => q.v);
    const unit = key === 'walking_speed_kmh' ? ' km/h' : ' cm';
    HD.line(c, {
      label: el.getAttribute('aria-label'), height: 66, x, y: [ext[0] - (ext[1] - ext[0]) * 0.15, ext[1] + (ext[1] - ext[0]) * 0.15], yNice: false,
      yAxis: false, xAxis: false, left: 2, right: 4, top: 6,
      series: [{ id: key, label: key === 'walking_speed_kmh' ? 'Walking speed' : 'Step length', type: 'line', points: pts, color: HD.color(0), width: 1.75, fmt: (v) => `${key === 'walking_speed_kmh' ? HD.f2(v) : HD.f1(v)}${unit}` }],
      tip: (near, best) => ({ title: HD.fMonthLong(HD.date(best.p.r.month)), rows: [{ label: best.s.label, value: best.s.fmt(best.p.v), color: HD.color(0) }] }),
    });
  },
  unmount: (el, c) => c.destroy(),
});

// ======================= Sleep and recovery =======================

const dailyAndMonthly = (el, c, field, unit, label, digits) => {
  if (!HD.ready(el, c, ready('heart', 'heart_monthly', 'period'))) return;
  const p = periodRow();
  if (!p) return;
  const first = d3.min(rowsOf('heart'), (r) => r.date);
  const x = HD.domain(p, { min: first ? `${first.slice(0, 7)}-01` : null });
  const daily = rowsOf('heart').filter((r) => r[field] !== null && r[field] !== '').map((r) => ({ d: HD.date(r.date), v: +r[field] })).filter((q) => q.d >= x[0] && q.d <= x[1]);
  const monthly = monthPts(rowsOf('heart_monthly'), field, x);
  if (!daily.length) return HD.message(c, 'No Oura Ring data in this range');
  const ext = d3.extent(daily, (q) => q.v);
  const fmt = (v) => `${digits ? HD.f1(v) : HD.f0(v)} ${unit}`;
  const lo = monthly.length ? monthly.reduce((a, b) => (b.v < a.v ? b : a)) : null;
  HD.line(c, {
    label, height: (w) => (w < 520 ? 230 : 250), x, y: [Math.floor(ext[0] - 1), Math.ceil(ext[1] + 1)], yTicks: 5,
    series: [
      { id: 'daily', label: 'That day', type: 'dots', points: daily, color: HD.color(0), dots: 1.75, opacity: 0.28, gap: 20 * 864e5, fmt },
      { id: 'monthly', label: 'Month average', type: 'line', points: monthly, color: HD.color(0), width: 2.25, dots: 3, gap: 20 * 864e5, fmt: (v) => `${HD.f1(v)} ${unit}` },
    ],
    labels: monthly.length ? [monthly[0], lo, monthly[monthly.length - 1]].filter((q, i, a) => q && a.indexOf(q) === i).map((q, i, a) => ({ d: q.d, v: q.v, text: HD.f1(q.v), pos: q === lo && a.length > 2 ? 'below' : 'above' })) : [],
  });
};
chartDraw('heart-chart', (el, c) => dailyAndMonthly(el, c, 'hr_low', 'bpm', 'Daily lowest heart rate with the monthly average', false));
chartDraw('breath-chart', (el, c) => dailyAndMonthly(el, c, 'resp_rate', 'per min', 'Nightly breathing rate with the monthly average', true));

chartDraw('sleep-chart', (el, c) => {
  if (!HD.ready(el, c, ready('sleep_monthly', 'period'))) return;
  const p = periodRow();
  const rows = rowsOf('sleep_monthly');
  if (!p || !rows.length) return HD.message(c, 'No sleep data yet');
  const x = HD.domain(p, { min: `${rows[0].month}-01` });
  const current = p.asof.slice(0, 7);
  const keys = [
    { key: 'deep_h', label: 'Deep', color: HD.color(0) },
    { key: 'rem_h', label: 'REM', color: HD.color(1) },
    { key: 'light_h', label: 'Light', color: HD.color(4) },
  ];
  const hm = (h) => `${Math.floor(h)} h ${String(Math.round((h % 1) * 60)).padStart(2, '0')} min`;
  HD.bars(c, {
    label: 'Average hours of deep, REM and light sleep per night for each month',
    height: (w) => (w < 520 ? 240 : 260), x, keys, yFormat: (v) => `${v} h`,
    refs: [{ y: REFS.sleep_goal, label: `${REFS.sleep_goal} hours` }],
    data: rows.map((r) => ({ ...r, d: HD.date(r.month), partial: r.month === current })),
    tip: (d) => ({
      title: HD.fMonthLong(d.d),
      rows: [{ label: 'Asleep', value: hm(d.asleep_h) }].concat(keys.map((k) => ({ label: k.label, value: hm(d[k.key]), color: k.color }))).concat([{ label: 'In bed', value: hm(d.in_bed_h) }]),
      note: `${d.nights} nights${d.partial ? ', month to date' : ''}`,
    }),
  });
});

// ======================= Care =======================

dash.draw('conditions', (ul) => {
  if (ready('nhs_conditions') !== 'ok') { ul.replaceChildren(); return; }
  const tone = (s) => (/^(No diabetes medication|Off NHS diabetes medicines)/.test(s) ? 'is-good' : /^Active/.test(s) ? 'is-warn' : 'is-none');
  ul.replaceChildren(...rowsOf('nhs_conditions').map((r) => {
    const li = document.createElement('li');
    const t = document.createElement('span'); t.className = 'hd-li-t'; t.textContent = r.condition;
    const s = document.createElement('span'); s.className = `hd-li-s hd-pill ${tone(r.status || '')}`; s.textContent = r.status;
    const d = document.createElement('span'); d.className = 'hd-li-d'; d.textContent = [r.since ? `Since ${r.since}` : null, HD.eagWords(r.detail)].filter(Boolean).join('. ');
    li.append(t, s, d);
    return li;
  }));
});

dash.draw('meds-now', (ul) => {
  if (ready('nhs_medicines', 'med_list', 'period') !== 'ok' || !periodRow()) { ul.replaceChildren(); return; }
  const asof = periodRow().asof;
  // NHS repeat medicines, plus glucose-lowering ones prescribed outside the NHS (Mounjaro), so the list is complete
  const now = [...rowsOf('nhs_medicines'), ...glucoseRows().filter((m) => m.own)].filter((m) => !m.end || m.end > asof);
  ul.replaceChildren(...now.map((m) => {
    const li = document.createElement('li');
    const t = document.createElement('span'); t.className = 'hd-li-t'; t.textContent = `${m.medicine} ${m.dose}`;
    const d = document.createElement('span'); d.className = 'hd-li-d'; d.textContent = `${m.purpose}${m.start ? `, since ${HD.fMonth(HD.date(m.start))}` : ''}${m.own ? '. Not in the NHS record' : ''}`;
    li.append(t, d);
    return li;
  }));
});

// The remission note under the HbA1c chart (18 Dec 2026). Remission needs an HbA1c under 48 at least 3 months after
// the last glucose-lowering medicine, Mounjaro included, so there is no test date while one is still taken.
dash.draw('remission-note', (el) => {
  if (ready('clinical_kpis', 'nhs_results') !== 'ok') { el.textContent = ''; return; }
  const k = rowsOf('clinical_kpis').find((r) => r.metric === 'diabetes_meds');
  if (!k) { el.textContent = ''; return; }
  const prose = (n) => (n.includes('(') ? n.split(' (')[0] : n.toLowerCase()); // "metformin", "Trulicity"
  const out = [];
  if (k.record_stop) {
    const after = rowsOf('nhs_results').filter((r) => r.marker === 'HbA1c' && r.value !== null && r.value !== '' && r.date > k.record_stop)
      .sort((a, b) => d3.ascending(a.date, b.date))[0];
    out.push(after
      ? `My HbA1c on ${HD.fDay(HD.date(after.date))} was ${after.value} mmol/mol, the first since ${prose(k.record_stop_name)} stopped on ${k.record_stop_label}.`
      : `My next HbA1c is the first since ${prose(k.record_stop_name)} stopped on ${k.record_stop_label}.`);
  }
  if (k.taking) out.push(`The remission test comes ${REFS.remission_months} months after my last ${k.taking} dose.`);
  else if (k.extra) out.push(`The last one stopped on ${k.now_label}, so that test is due from ${k.extra}.`);
  el.textContent = out.join(' ');
});

// ======================= Since your last visit =======================
// A returning visitor sees what's new since their last visit on an earlier day (18 Dec 2026): new weigh-ins, with the
// weight then and now, new blood and urine test results from the NHS record, and more days of sleep and heart rate. Each part links to its page.
// The browser keeps one item, hd-last-visit in local storage: the day of the visit and what the data held then
// (latest weigh-in date and weight, number of blood and urine test results, latest day of heart data), plus the same for the visit
// before, so the line stays all day. Nothing is sent anywhere (Cookie policy). A first visit shows nothing, and nor
// does the bake (?hd-prerender=1), so the baked page never carries anyone's last visit.
HD.sinceVisit = (now, weighIns, saved, today) => {
  let prev = null, prevDay = null;
  if (saved && saved.day === today) { prev = saved.prevSnap || null; prevDay = saved.prevDay || null; }
  else if (saved && saved.day && saved.day < today && saved.snap) { prev = saved.snap; prevDay = saved.day; }
  const store = { day: today, snap: now, prevDay, prevSnap: prev };
  const parts = [];
  if (prev && prevDay) {
    const newWeighIns = prev.w ? weighIns.filter((d) => d > prev.w).length : 0;
    if (newWeighIns) parts.push({ page: 'weight-and-body-composition', n: newWeighIns, kind: 'weigh-in', from: prev.kg, to: now.kg });
    const results = Math.max(0, (now.r || 0) - (+prev.r || 0));
    if (prev.r !== undefined && results) parts.push({ page: 'blood-test-results', n: results, kind: 'result' });
    const days = prev.h && now.h > prev.h ? Math.round((Date.parse(`${now.h}T00:00:00Z`) - Date.parse(`${prev.h}T00:00:00Z`)) / 864e5) : 0;
    if (days > 0) parts.push({ page: 'sleep-and-resting-heart-rate', n: days, kind: 'day' });
  }
  return { store, prevDay, parts };
};
dash.draw('since-visit', (el) => {
  const hide = () => { el.hidden = true; el.replaceChildren(); };
  if (/[?&]hd-prerender=1\b/.test(location.search)) { hide(); return; }
  if (ready('withings', 'nhs_results', 'heart') !== 'ok') { hide(); return; }
  const KEY = 'hd-last-visit';
  const today = new Intl.DateTimeFormat('en-CA', { timeZone: 'Europe/London', year: 'numeric', month: '2-digit', day: '2-digit' }).format(new Date());
  const weights = rowsOf('withings').filter((r) => r.weight_kg !== null && r.weight_kg !== '' && r.date).sort((a, b) => d3.ascending(a.date, b.date));
  const last = weights[weights.length - 1];
  const hearts = rowsOf('heart').map((r) => r.date).filter(Boolean).sort();
  const now = {
    w: last ? last.date : '', kg: last ? +last.weight_kg : null, h: hearts[hearts.length - 1] || '',
    r: rowsOf('nhs_results').filter((x) => x.setting === 'Blood test' || x.setting === 'Urine test').length,
  };
  let saved = null;
  try { saved = JSON.parse(localStorage.getItem(KEY) || 'null'); } catch (e) { saved = null; }
  const { store, prevDay, parts } = HD.sinceVisit(now, weights.map((r) => r.date), saved, today);
  try { localStorage.setItem(KEY, JSON.stringify(store)); } catch (e) { /* private browsing: forgotten next visit */ }
  if (!parts.length) { hide(); return; }
  const kg = d3.format('.1f');
  const plural = (n, word) => `${d3.format(',')(n)} ${word}${n === 1 ? '' : 's'}`;
  const out = [document.createTextNode('Since your last visit on '), Object.assign(document.createElement('b'), { textContent: HD.fDay(HD.date(prevDay)) }), document.createTextNode(': ')];
  parts.forEach((p, i) => {
    if (i) out.push(document.createTextNode(i === parts.length - 1 ? ' and ' : ', '));
    const a = document.createElement('a');
    a.className = 'hd-jump';
    a.href = `/${p.page}`;
    a.dataset.pageLink = p.page;
    a.textContent = p.kind === 'weigh-in' ? `${plural(p.n, 'new weigh-in')}`
      : p.kind === 'result' ? `${plural(p.n, 'new test result')}`
        : `${plural(p.n, 'more day')} of sleep and heart rate`;
    out.push(a);
    if (p.kind === 'weigh-in' && Number.isFinite(p.from) && Number.isFinite(p.to)) out.push(document.createTextNode(` (${kg(p.from)} to ${kg(p.to)} kg)`));
  });
  out.push(document.createTextNode('.'));
  el.replaceChildren(...out);
  el.hidden = false;
});

// ======================= Milestones =======================

dash.draw('timeline', (ol) => {
  if (ready('milestones') !== 'ok') { ol.replaceChildren(); return; }
  const cat = dash.params().mcat || 'key';
  const items = rowsOf('milestones').filter((e) => cat === 'all' || (cat === 'key' ? e.highlight : e.category === cat));
  const out = [];
  let year = null;
  items.forEach((e) => {
    const d = HD.date(e.date);
    const y = d.getUTCFullYear();
    if (y !== year) {
      year = y;
      const li = document.createElement('li');
      li.className = 'hd-tl is-year';
      const a = document.createElement('span'); a.className = 'hd-tl__date'; a.textContent = String(y);
      const b = document.createElement('span'); b.className = 'hd-tl__dot';
      li.append(a, b, document.createElement('span'));
      out.push(li);
    }
    const li = document.createElement('li');
    li.className = `hd-tl${e.key ? ' is-key' : ''}`;
    li.dataset.cat = e.category;
    const a = document.createElement('span'); a.className = 'hd-tl__date'; a.textContent = d3.utcFormat('%-d %b')(d);
    const b = document.createElement('span'); b.className = 'hd-tl__dot';
    const body = document.createElement('div'); body.className = 'hd-tl__body';
    const t = document.createElement('p'); t.className = 'hd-tl__t'; t.textContent = e.title;
    const tag = document.createElement('span'); tag.className = 'hd-tl__tag'; tag.textContent = e.category === 'Medication' ? 'Medicines' : e.category === 'Prevention' ? 'Vaccine' : e.category;
    t.append(tag);
    body.append(t);
    if (e.detail) { const dd = document.createElement('p'); dd.className = 'hd-tl__d'; dd.textContent = e.detail; body.append(dd); }
    if (e.source) { const src = document.createElement('p'); src.className = 'hd-tl__src'; src.textContent = e.source; body.append(src); }
    li.append(a, b, body);
    out.push(li);
  });
  if (!items.length) {
    const li = document.createElement('li');
    li.className = 'hd-tl';
    li.append(document.createElement('span'), document.createElement('span'), Object.assign(document.createElement('p'), { className: 'hd-tl__d', textContent: 'Nothing in this group yet.' }));
    out.push(li);
  }
  ol.replaceChildren(...out);
});

// ======================= Typefaces =======================
// Poppins, DM Sans and Fraunces come from fonts.css (8 Dec 2026: build_pages.py makes it and the font files from the
// brand_fonts file, so they load with the page instead of after the data). Charts are drawn again if the faces
// arrive after the first drawing, since their margins are measured from the text.
const REDRAW = ['hero-chart', 'weight-chart', 'comp-chart', 'sugar-chart', 'bp-chart', 'chol-chart', 'activity-chart', 'workouts-chart', 'mini-chart', 'heart-chart', 'breath-chart', 'sleep-chart', 'spark', 'bt-days', 'bt-rows', 'bt-axis'];
if (document.fonts && document.fonts.status !== 'loaded') document.fonts.ready.then(() => REDRAW.forEach((n) => dash.draw(n)));

// ======================= About =======================

dash.draw('coverage-rows', (tbody) => {
  if (ready('coverage') !== 'ok') { tbody.replaceChildren(); return; }
  tbody.replaceChildren(...rowsOf('coverage').map((r) => {
    const tr = document.createElement('tr');
    tr.dataset.key = r.source;
    [r.source, r.what, r.first, r.last, d3.format(',')(r.rows)].forEach((v, i) => {
      const td = document.createElement('td');
      if (i === 0) { td.className = 'hd-td-test'; td.append(HD.sourceLinks(v)); } else td.textContent = v;
      tr.append(td);
    });
    return tr;
  }));
});
