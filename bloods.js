/* Richard's Health: blood tests (26 Nov 2026). Loaded after app.js.
   Every GP blood and urine test from the NHS App: a square for each result on each test day, then test by test with
   every reading against the lab's normal range, and the whole record as a table. */

// ======================= What each test is, and where it sits =======================
// [marker in nhs_results, group (the data-group of its block in index.html), name shown, what it measures]
const BT_TESTS = [
  ['HbA1c', 'diabetes', 'HbA1c', 'Average blood sugar over the last two to three months'],
  ['Non-HDL cholesterol', 'cholesterol', 'Non-HDL cholesterol', 'All the cholesterol that can clog arteries'],
  ['HDL cholesterol', 'cholesterol', 'HDL cholesterol', 'The protective kind, cleared away from the arteries'],
  ['Total cholesterol', 'cholesterol', 'Total cholesterol', 'All the cholesterol in the blood'],
  ['Cholesterol ratio', 'cholesterol', 'Cholesterol ratio', 'Total cholesterol divided by HDL. Lower is better'],
  ['LDL cholesterol', 'cholesterol', 'LDL cholesterol', 'The main harmful kind'],
  ['Triglycerides', 'cholesterol', 'Triglycerides', 'Fats from food, carried in the blood'],
  ['TSH (thyroid)', 'thyroid', 'TSH', 'The signal that drives the thyroid. Low can mean it is overactive'],
  ['Free T4 (thyroid)', 'thyroid', 'Free T4', 'The main hormone the thyroid makes'],
  ['Free T3 (thyroid)', 'thyroid', 'Free T3', 'The active form of thyroid hormone'],
  ['TSH receptor antibody', 'thyroid', 'TSH receptor antibody', 'Antibodies that can make the thyroid overactive'],
  ['Ferritin', 'iron', 'Ferritin', 'Iron stores. Can run high with inflammation or a fatty liver'],
  ['Vitamin B12', 'iron', 'Vitamin B12', 'Needed for nerves and red blood cells'],
  ['Folate', 'iron', 'Folate', 'A B vitamin needed to make red blood cells'],
  ['Vitamin D', 'iron', 'Vitamin D', 'For bones and muscles'],
  ['CRP (inflammation)', 'iron', 'CRP', 'A general sign of inflammation or infection'],
  ['ALT (liver)', 'liver', 'ALT', 'A liver enzyme that rises when the liver is under strain'],
  ['ALP (liver)', 'liver', 'Alkaline phosphatase', 'An enzyme from the liver and bones'],
  ['Bilirubin (liver)', 'liver', 'Bilirubin', 'A pigment the liver clears from old red cells'],
  ['Albumin', 'liver', 'Albumin', 'The main protein the liver makes'],
  ['eGFR (kidney)', 'kidneys', 'eGFR', 'How well the kidneys filter, worked out from creatinine'],
  ['Creatinine', 'kidneys', 'Creatinine', 'A waste product from muscle that the kidneys clear'],
  ['Sodium', 'kidneys', 'Sodium', 'The body’s salt balance'],
  ['Potassium', 'kidneys', 'Potassium', 'A salt that keeps nerves and the heart working'],
  ['Urine ACR (kidney)', 'kidneys', 'Urine albumin to creatinine ratio', 'Protein leaking into urine, an early sign of kidney strain'],
  ['Urine albumin', 'kidneys', 'Urine albumin', 'Protein in the urine sample'],
  ['Urine creatinine', 'kidneys', 'Urine creatinine', 'How concentrated the urine sample was'],
  ['Haemoglobin', 'blood-count', 'Haemoglobin', 'The protein in red cells that carries oxygen'],
  ['Red cells', 'blood-count', 'Red blood cells', 'How many red cells there are'],
  ['Haematocrit', 'blood-count', 'Haematocrit', 'The share of the blood made up of red cells'],
  ['MCV', 'blood-count', 'MCV', 'The average size of a red cell'],
  ['MCH', 'blood-count', 'MCH', 'The average haemoglobin in a red cell'],
  ['MCHC', 'blood-count', 'MCHC', 'How concentrated the haemoglobin in red cells is'],
  ['RDW', 'blood-count', 'RDW', 'How much red cells vary in size'],
  ['Hypochromic cells', 'blood-count', 'Hypochromic cells', 'The share of pale red cells, a sign of low iron'],
  ['White cells', 'blood-count', 'White blood cells', 'The cells that fight infection'],
  ['Neutrophils', 'blood-count', 'Neutrophils', 'White cells that fight bacteria'],
  ['Lymphocytes', 'blood-count', 'Lymphocytes', 'White cells that fight viruses'],
  ['Monocytes', 'blood-count', 'Monocytes', 'White cells that clear up debris'],
  ['Eosinophils', 'blood-count', 'Eosinophils', 'White cells involved in allergies'],
  ['Basophils', 'blood-count', 'Basophils', 'White cells involved in allergies and inflammation'],
  ['Platelets', 'blood-count', 'Platelets', 'Cell fragments that help blood clot'],
  ['Mean platelet volume', 'blood-count', 'Mean platelet volume', 'The average size of a platelet'],
  ['Adjusted calcium', 'bone', 'Calcium (adjusted)', 'Calcium, corrected for the albumin that carries it'],
  ['Calcium', 'bone', 'Calcium', 'All the calcium in the blood'],
  ['Phosphate', 'bone', 'Phosphate', 'A mineral that works with calcium in the bones'],
  ['Creatine kinase', 'bone', 'Creatine kinase', 'An enzyme released by working or damaged muscle'],
  ['Testosterone', 'hormones', 'Testosterone', 'The main male sex hormone'],
  ['Free testosterone', 'hormones', 'Free testosterone', 'Testosterone not bound to proteins, worked out by the lab'],
  ['SHBG', 'hormones', 'SHBG', 'The protein that carries sex hormones in the blood'],
  ['FSH', 'hormones', 'FSH', 'A pituitary hormone that regulates the testes'],
  ['LH', 'hormones', 'LH', 'A pituitary hormone that tells the testes to make testosterone'],
  ['Oestradiol', 'hormones', 'Oestradiol', 'The main oestrogen, made in small amounts in men'],
  ['Prolactin', 'hormones', 'Prolactin', 'A hormone from the pituitary gland'],
  ['PSA', 'hormones', 'PSA', 'A protein made by the prostate'],
  ['Inhaled allergens (RAST)', 'other', 'Inhaled allergens', 'Allergy antibodies to dust mites, pets, moulds and pollens'],
];
const BT_INFO = new Map(BT_TESTS.map(([marker, group, name, about], order) => [marker, { marker, group, name, about, order }]));
// a test not listed yet still shows, under "Allergy and other tests", by its name in the record
const btInfo = (marker) => BT_INFO.get(marker) || { marker, group: 'other', name: marker, about: '', order: BT_TESTS.length };
const btRefs = () => (window.HD && window.HD.REFS) || { hba1c_normal: 42, hba1c_diabetes: 48, non_hdl_target: 2.5 };
const BT_TONE = { ok: 'var(--hd-bt-ok)', warn: 'var(--hd-bt-warn)', bad: 'var(--color-bad)', none: 'var(--color-fg-muted)' };
const BT_PILL = { ok: 'is-good', warn: 'is-warn', bad: 'is-bad', none: 'is-none' };
const BT_STACK = { bad: 0, warn: 1, ok: 2, none: 3 };
const btRows = (id) => (Array.isArray(dash.data(id).data) ? dash.data(id).data : []);
const btState = (...ids) => {
  let st = 'ok';
  for (const id of ids) {
    const s = dash.data(id).status;
    if (s === 'loading') return 'loading';
    if (s !== 'ok') st = s;
  }
  return st;
};
const btParse = d3.utcParse('%Y-%m-%d');
const btDay = d3.utcFormat('%-d %b %Y');
const btEnc = (s) => String(s).replace(/%/g, '%25').replace(/&/g, '%26').replace(/=/g, '%3D');
const btMotion = () => !(window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches);

// ======================= Calculations =======================

dash.calc('bloods_results', {
  title: 'Blood and urine test results, with their status',
  description: 'Every GP blood and urine test result, and whether it was in range: inside the normal range the lab printed with it, as the NHS App flags it. HbA1c has no lab range, so it uses the diabetes bands (under 42 normal, 42 to 47 raised, 48 and over the diabetes range), and each HbA1c also carries the average blood sugar it works out to, in mmol/L (eq); non-HDL cholesterol uses the target of under 2.5 for people on a statin.',
  inputs: ['nhs_results'],
  fn: (results) => {
    const refs = btRefs();
    const num = (v) => (v === null || v === undefined || v === '' || isNaN(+v) ? null : +v);
    const span = (lo, hi) => (lo === null && hi === null ? '' : lo === null || lo === 0 ? `up to ${hi}` : hi === null ? `${lo} or more` : `${lo} to ${hi}`);
    return results.filter((r) => r.setting === 'Blood test' || r.setting === 'Urine test').map((r) => {
      const v = num(r.value), lo = num(r.ref_low), hi = num(r.ref_high), q = r.qualifier || '';
      let range = span(lo, hi), tone = 'none', status = 'No range given';
      if (r.marker === 'HbA1c' && v !== null) {
        range = `under ${refs.hba1c_normal} (${HD.eagText(refs.hba1c_normal)})`;
        [tone, status] = v >= refs.hba1c_diabetes ? ['bad', 'Diabetes range'] : v >= refs.hba1c_normal ? ['warn', 'Raised'] : ['ok', 'Normal'];
      } else if (r.marker === 'Non-HDL cholesterol' && v !== null) {
        range = `target under ${refs.non_hdl_target}`;
        [tone, status] = v >= refs.non_hdl_target ? ['warn', 'Above target'] : ['ok', 'On target'];
      } else if (r.flag === 'below' || r.flag === 'above') {
        [tone, status] = ['bad', r.flag === 'below' ? 'Below range' : 'Above range'];
      } else if (r.flag === 'within') {
        [tone, status] = ['ok', 'In range'];
      } else if (v === null) {
        [tone, status] = /within the normal range/i.test(r.note || '') ? ['ok', 'In range'] : ['none', 'No result'];
      } else if ((q === '>' && lo !== null && v >= lo) || (q === '<' && hi !== null && v <= hi)) {
        [tone, status] = ['ok', 'In range'];
      } else if (lo !== null || hi !== null) {
        [tone, status] = lo !== null && v < lo ? ['bad', 'Below range'] : hi !== null && v > hi ? ['bad', 'Above range'] : ['ok', 'In range'];
      }
      return {
        date: r.date, marker: r.marker, value: v, text: v === null ? 'Not calculated' : `${q ? `${q} ` : ''}${r.value}`,
        unit: r.unit || '', eq: r.marker === 'HbA1c' && v !== null ? HD.eagText(v) : '', ref_low: lo, ref_high: hi, range, qualifier: q, tone, status, note: r.note || '',
      };
    }).sort((a, b) => d3.ascending(a.date, b.date) || d3.ascending(a.marker, b.marker));
  },
});

dash.calc('bloods_tests', {
  title: 'Each blood and urine test: first and latest result',
  description: 'For each test: how many times it was done, its first and latest result, and the status of the latest.',
  inputs: ['bloods_results'],
  fn: (results) => {
    const parse = d3.utcParse('%Y-%m-%d'), mon = d3.utcFormat('%b %Y'), day = d3.utcFormat('%-d %b %Y');
    return d3.groups(results, (r) => r.marker).map(([marker, rs]) => {
      const a = rs[0], b = rs[rs.length - 1]; // results are in date order
      return {
        marker, tests: rs.length, unit: b.unit, range: b.range,
        latest: b.text, latest_eq: b.eq, latest_value: b.value, latest_date: b.date, latest_label: day(parse(b.date)), tone: b.tone, status: b.status,
        first: a.text, first_eq: a.eq, first_date: a.date, first_label: mon(parse(a.date)), first_status: a.status,
        outside: rs.filter((r) => r.tone === 'bad').length,
      };
    });
  },
});

dash.calc('bloods_overview', {
  title: 'Blood tests at a glance',
  description: 'The latest full set of tests (the most recent test day with 10 or more results) against the first, and how many results on any day were outside the normal range. Results with no range or target are not counted as in or out.',
  inputs: ['bloods_results'],
  fn: (results) => {
    if (!results.length) return [];
    const parse = d3.utcParse('%Y-%m-%d'), long = d3.utcFormat('%-d %B %Y'), short = d3.utcFormat('%-d %b %Y');
    const mon = d3.utcFormat('%b %Y'), monLong = d3.utcFormat('%B %Y');
    const days = d3.groups(results, (r) => r.date);
    const full = days.filter(([, rs]) => rs.length >= 10);
    const [firstDay, firstRs] = full.length ? full[0] : days[0];
    const [lastDay, lastRs] = full.length ? full[full.length - 1] : days[days.length - 1];
    const judged = (rs) => rs.filter((r) => r.tone !== 'none');
    const off = (rs) => judged(rs).filter((r) => r.tone !== 'ok');
    const outside = results.filter((r) => r.tone === 'bad');
    const nowOff = off(lastRs).length, thenOff = off(firstRs).length;
    return [{
      metric: 'bloods', results: results.length, days: days.length, tests: new Set(results.map((r) => r.marker)).size,
      first_label: monLong(parse(days[0][0])), latest_long: long(parse(days[days.length - 1][0])),
      panel_long: long(parse(lastDay)), panel_short: short(parse(lastDay)),
      panel_total: judged(lastRs).length, panel_ok: judged(lastRs).length - nowOff,
      panel_exceptions: off(lastRs).map((r) => `${btInfo(r.marker).name} (${r.status.toLowerCase()})`).join(', ') || 'none',
      first_panel_label: mon(parse(firstDay)), first_panel_total: judged(firstRs).length, first_panel_ok: judged(firstRs).length - thenOff,
      delta_abs: Math.abs(thenOff - nowOff), delta_dir: nowOff < thenOff ? 'down' : nowOff > thenOff ? 'up' : 'flat',
      outside: outside.length, last_outside_long: outside.length ? long(parse(outside[outside.length - 1].date)) : 'never',
    }];
  },
});

// ======================= Shared pieces for the drawings =======================

// the time axis every small chart shares, so a column of dots lines up across the whole section
const btDomain = (results) => {
  const ext = d3.extent(results, (r) => btParse(r.date));
  return ext[0] ? [d3.utcDay.offset(ext[0], -45), d3.utcDay.offset(ext[1], 45)] : null;
};

// tooltip in the page's style; it sits above the pointer, or below when there is no room
const btTip = (box, tip, px, py, content) => {
  tip.replaceChildren();
  const t = document.createElement('div');
  t.className = 'hd-tip__t';
  t.textContent = content.title;
  tip.append(t);
  (content.rows || []).filter(Boolean).forEach((r) => {
    const row = document.createElement('div');
    row.className = 'hd-tip__r';
    const l = document.createElement('span');
    if (r.color) {
      const sw = document.createElement('i');
      sw.className = `hd-sw hd-bt-tipsw${r.shape ? ` is-${r.shape}` : ''}`;
      sw.style.background = r.color;
      l.append(sw);
    }
    l.append(document.createTextNode(r.label));
    const v = document.createElement('b');
    v.textContent = r.value;
    row.append(l, v);
    tip.append(row);
  });
  if (content.note) {
    const n = document.createElement('div');
    n.className = 'hd-tip__n';
    n.textContent = content.note;
    tip.append(n);
  }
  tip.classList.add('is-on');
  const bw = box.clientWidth, tw = tip.offsetWidth, th = tip.offsetHeight;
  const x = Math.max(0, Math.min(bw - tw, px - tw / 2));
  let y = py - th - 12;
  if (box.getBoundingClientRect().top + y < 8) y = py + 16;
  tip.style.left = `${Math.round(x)}px`;
  tip.style.top = `${Math.round(y)}px`;
};

const btResultTip = (r) => ({
  title: btInfo(r.marker).name,
  rows: [
    { label: btDay(btParse(r.date)), value: `${r.text}${r.unit ? ` ${r.unit}` : ''}${r.eq ? ` (${r.eq})` : ''}` },
    { label: r.marker === 'Non-HDL cholesterol' ? 'Target' : 'Normal range', value: r.range || 'none given' },
    { label: r.status, value: '', color: BT_TONE[r.tone], shape: r.tone },
  ],
  // a note that only repeats the status adds nothing
  note: r.note && !/^(low|high|normal)$/i.test(r.note) ? r.note : null,
});

// one shape per status, so the colour is never the only clue: square in range, circle for raised or above target,
// diamond for outside the range, hollow square for no range
const btShape = (sel, size, cx, cy, tone) => {
  if (tone === 'bad') {
    const h = size * 0.62;
    return sel.append('path').attr('d', `M${cx},${cy - h}L${cx + h},${cy}L${cx},${cy + h}L${cx - h},${cy}Z`);
  }
  if (tone === 'warn') return sel.append('circle').attr('cx', cx).attr('cy', cy).attr('r', size * 0.56);
  const s = tone === 'none' ? size - 1 : size;
  return sel.append('rect').attr('x', cx - s / 2).attr('y', cy - s / 2).attr('width', s).attr('height', s);
};
const btPaint = (sel, tone) => {
  if (tone === 'none') return sel.style('fill', 'var(--color-bg)').style('stroke', BT_TONE.none).attr('stroke-width', 1);
  return sel.style('fill', BT_TONE[tone]);
};

// ======================= Every result, by test day =======================

dash.draw('bt-days', {
  mount: (el) => {
    el.replaceChildren();
    const box = document.createElement('div');
    box.className = 'hd-viz hd-bt-days__viz';
    const svgNode = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
    svgNode.setAttribute('class', 'hd-svg');
    const tip = document.createElement('div');
    tip.className = 'hd-tip';
    box.append(svgNode, tip);
    el.append(box);
    return { box, svg: d3.select(svgNode), tip, drawn: false };
  },
  update: (el, c) => {
    const st = btState('bloods_results');
    if (st === 'loading') { el.classList.add('dash-skeleton'); return; }
    el.classList.remove('dash-skeleton');
    const results = btRows('bloods_results');
    const { svg, box, tip } = c;
    svg.selectAll('*').remove();
    if (st !== 'ok' || !results.length) {
      svg.attr('viewBox', null).attr('width', '100%').attr('height', 40);
      svg.append('text').attr('class', 'hd-tick').attr('x', 0).attr('y', 24).text(st === 'ok' ? 'No test results yet' : 'Failed to load');
      return;
    }
    el.style.minHeight = '0px';
    const days = d3.groups(results, (r) => r.date).map(([date, rs]) => ({
      // stacked like a bar: outside the range at the foot, then raised, in range, and no range on top
      date, d: btParse(date), rs: rs.slice().sort((a, b) => BT_STACK[a.tone] - BT_STACK[b.tone] || btInfo(a.marker).order - btInfo(b.marker).order),
    }));
    const W = Math.max(280, Math.floor(el.clientWidth || 600));
    const n = days.length, band = W / n, gap = 2;
    // up to four squares a row, as large as the column allows (3 to 10 px)
    let k = 4, sq = Math.floor((band * 0.7 - (k - 1) * gap) / k);
    if (sq < 6) { k = 3; sq = Math.floor((band * 0.8 - (k - 1) * gap) / k); }
    if (sq < 4) { k = 2; sq = Math.floor((band * 0.86 - gap) / 2); }
    sq = Math.max(3, Math.min(10, sq));
    const step = sq + gap;
    const rowsMax = Math.ceil(d3.max(days, (dd) => dd.rs.length) / k);
    const top = 6, plotH = rowsMax * step - gap, base = top + plotH;
    const H = base + 50;
    const fmtShort = d3.utcFormat('%b'), fmtLong = d3.utcFormat('%-d %b');
    const off = results.filter((r) => r.tone === 'bad').length;
    svg.attr('viewBox', `0 0 ${W} ${H}`).attr('width', '100%').attr('height', H).attr('role', 'img')
      .attr('aria-label', `Every blood and urine test result as a mark, on ${n} test days from ${btDay(days[0].d)} to ${btDay(days[n - 1].d)}. ${off} results were outside the normal range.`);

    const gCols = svg.append('g');
    const pts = [];
    days.forEach((dd, i) => {
      const cx = band * (i + 0.5), bw = k * sq + (k - 1) * gap, x0 = cx - bw / 2;
      const col = gCols.append('g').attr('class', 'hd-bt-col');
      col.append('rect').attr('class', 'hd-bt-colbg').attr('x', cx - band / 2 + 1).attr('width', band - 2).attr('y', 0).attr('height', base + 4);
      dd.rs.forEach((r, j) => {
        const sx = x0 + (j % k) * step + sq / 2, sy = base - Math.floor(j / k) * step - sq / 2;
        const mark = btPaint(btShape(col, sq, sx, sy, r.tone), r.tone).attr('class', 'hd-bt-sq').attr('data-marker', r.marker);
        pts.push({ x: sx, y: sy, r, i, mark });
      });
      dd.cx = cx;
      dd.top = base - Math.ceil(dd.rs.length / k) * step;
    });

    // day labels, then each year under its own days
    const probe = svg.append('text').attr('class', 'hd-bt-day').text('23 Apr');
    const longFits = probe.node().getComputedTextLength() + 8 <= band;
    probe.text('Aug');
    const every = Math.max(1, Math.ceil((probe.node().getComputedTextLength() + 6) / band));
    probe.remove();
    const gl = svg.append('g');
    days.forEach((dd, i) => {
      if (i % every && i !== n - 1) return;
      gl.append('text').attr('class', 'hd-bt-day').attr('x', dd.cx).attr('y', base + 18).attr('text-anchor', 'middle')
        .text(longFits ? fmtLong(dd.d) : fmtShort(dd.d));
    });
    d3.groups(days, (dd) => dd.d.getUTCFullYear()).forEach(([year, ds]) => {
      const a = ds[0].cx - band / 2 + 3, b = ds[ds.length - 1].cx + band / 2 - 3;
      gl.append('line').attr('class', 'hd-bt-yearrule').attr('x1', a).attr('x2', b).attr('y1', base + 28.5).attr('y2', base + 28.5);
      gl.append('text').attr('class', 'hd-bt-year').attr('x', a).attr('y', base + 44).text(String(year));
    });

    // hover: the nearest square names its test and lights up that test on every day; elsewhere in a column, the day's tally
    const overlay = svg.append('rect').attr('class', 'hd-overlay hd-bt-overlay').attr('x', 0).attr('y', 0).attr('width', W).attr('height', base + 6);
    const hit = Math.max(9, step * 1.1);
    let current = null;
    const clear = () => {
      svg.classed('is-hovering', false);
      gCols.selectAll('.is-hot').classed('is-hot', false);
      tip.classList.remove('is-on');
      current = null;
    };
    const show = (ev) => {
      const [mx, my] = d3.pointer(ev, svg.node());
      const scale = box.clientWidth / W || 1;
      let best = null, bd = Infinity;
      pts.forEach((p) => { const dist = Math.hypot(p.x - mx, p.y - my); if (dist < bd) { bd = dist; best = p; } });
      gCols.selectAll('.is-hot').classed('is-hot', false);
      svg.classed('is-hovering', true);
      if (best && bd <= hit) {
        current = best.r.marker;
        gCols.selectAll('.hd-bt-sq').filter(function () { return this.getAttribute('data-marker') === current; }).classed('is-hot', true);
        const tests = pts.filter((p) => p.r.marker === current).length;
        const content = btResultTip(best.r);
        content.note = [content.note, `${tests} result${tests === 1 ? '' : 's'} for this test. Click to see them all.`].filter(Boolean).join('. ');
        btTip(box, tip, best.x * scale, best.y * scale - sq, content);
        return;
      }
      current = null;
      const i = Math.max(0, Math.min(n - 1, Math.floor(mx / band)));
      const dd = days[i];
      d3.select(gCols.selectAll('.hd-bt-col').nodes()[i]).classed('is-hot', true);
      const count = (t) => dd.rs.filter((r) => r.tone === t).length;
      btTip(box, tip, dd.cx * scale, Math.max(0, dd.top) * scale, {
        title: d3.utcFormat('%-d %B %Y')(dd.d),
        rows: [
          { label: 'Results', value: String(dd.rs.length) },
          count('ok') ? { label: 'In range or on target', value: String(count('ok')), color: BT_TONE.ok, shape: 'ok' } : null,
          count('warn') ? { label: 'Raised or above target', value: String(count('warn')), color: BT_TONE.warn, shape: 'warn' } : null,
          count('bad') ? { label: 'Outside the normal range', value: String(count('bad')), color: BT_TONE.bad, shape: 'bad' } : null,
          count('none') ? { label: 'No range given', value: String(count('none')), color: 'transparent', shape: 'none' } : null,
        ],
      });
    };
    // a tap shows the square; a click with a mouse or pen also jumps to its test
    let pointer = 'mouse';
    overlay.on('pointermove', show).on('pointerdown', (ev) => { pointer = ev.pointerType; show(ev); })
      .on('pointerleave', (ev) => { if (ev.pointerType !== 'touch') clear(); })
      .on('click', () => { if (pointer !== 'touch' && current) btJump(current); });

    if (!c.drawn && btMotion() && !HD.still) {
      gCols.selectAll('.hd-bt-col').each(function (_, i) {
        d3.select(this).selectAll('.hd-bt-sq').style('opacity', 0).transition().delay(120 + i * 40).duration(420).style('opacity', null);
      });
    }
    c.drawn = true;
  },
  unmount: () => {},
});

// open a test's block, bring its row into view and mark it for a moment
const btJump = (marker) => {
  const find = () => [...document.querySelectorAll('.hd-bt-row')].find((tr) => tr.getAttribute('data-bt-row') === marker);
  const row = find();
  if (!row) return;
  const block = row.closest('details');
  if (block && !block.open) block.open = true;
  setTimeout(() => {
    const r = find();
    if (!r) return;
    r.scrollIntoView({ behavior: btMotion() ? 'smooth' : 'auto', block: 'center' });
    r.classList.add('is-flash');
    setTimeout(() => r.classList.remove('is-flash'), 1800);
  }, 60);
};

// ======================= Test by test =======================

// small chart of every result for one test: the lab's normal range as a band (stepping where the lab changed it),
// a line through the results, a dot for each, and a square for the latest
const btSpark = (box, t, rs, xd) => {
  const svg = d3.select(box).select('svg');
  svg.selectAll('*').remove();
  const W = Math.floor(box.clientWidth);
  if (W < 40 || !xd) return;
  const H = Math.floor(box.clientHeight) || 44;
  const refs = btRefs();
  svg.attr('viewBox', `0 0 ${W} ${H}`).attr('width', W).attr('height', H).attr('role', 'img')
    .attr('aria-label', `${btInfo(t.marker).name}: ${rs.length} result${rs.length === 1 ? '' : 's'}, from ${t.first} in ${t.first_label} to ${t.latest} on ${t.latest_label}`);
  const x = d3.scaleUtc().domain(xd).range([6, W - 8]);
  const vals = rs.filter((r) => r.value !== null).map((r) => r.value);
  if (!vals.length) return;
  let lo, hi;
  if (t.marker === 'HbA1c') {
    [lo, hi] = [25, Math.max(66, d3.max(vals) + 4)];
  } else {
    // the range edges count only when they sit near the results, so a wide range doesn't flatten them
    const dmin = d3.min(vals), dmax = d3.max(vals), spread = dmax - dmin || Math.abs(dmax) * 0.1 || 1;
    const edges = rs.flatMap((r) => [r.ref_low, r.ref_high]).filter((v) => v !== null && v >= dmin - 2 * spread && v <= dmax + 2 * spread);
    if (t.marker === 'Non-HDL cholesterol') edges.push(refs.non_hdl_target);
    lo = Math.min(dmin, ...edges);
    hi = Math.max(dmax, ...edges);
    const pad = (hi - lo) * 0.16 || spread * 0.5;
    lo -= pad;
    hi += pad;
  }
  const y = d3.scaleLinear().domain([lo, hi]).range([H - 6, 6]);
  const clampY = (v) => Math.max(0, Math.min(H, y(v)));
  const g = svg.append('g');

  // year lines, the same on every row
  d3.utcYears(d3.utcYear.ceil(xd[0]), xd[1]).forEach((d) => {
    const px = Math.round(x(d)) + 0.5;
    g.append('line').attr('class', 'hd-bt-yline').attr('x1', px).attr('x2', px).attr('y1', 0).attr('y2', H);
  });

  // bands
  const band = (x0, x1, v0, v1, cls) => {
    const a = clampY(v1), b = clampY(v0);
    if (b - a <= 0 || x1 - x0 <= 0) return;
    g.append('rect').attr('class', cls).attr('x', x0).attr('width', x1 - x0).attr('y', a).attr('height', b - a);
  };
  const [X0, X1] = x.range();
  if (t.marker === 'HbA1c') {
    band(X0, X1, -1e9, refs.hba1c_normal, 'hd-band--ok');
    band(X0, X1, refs.hba1c_normal, refs.hba1c_diabetes, 'hd-band--warn');
    band(X0, X1, refs.hba1c_diabetes, 1e9, 'hd-band--bad');
  } else if (t.marker === 'Non-HDL cholesterol') {
    band(X0, X1, -1e9, refs.non_hdl_target, 'hd-band--ok');
  } else {
    rs.forEach((r, i) => {
      if (r.ref_low === null && r.ref_high === null) return;
      const a = i ? (x(btParse(rs[i - 1].date)) + x(btParse(r.date))) / 2 : X0;
      const b = i < rs.length - 1 ? (x(btParse(r.date)) + x(btParse(rs[i + 1].date))) / 2 : X1;
      band(a, b, r.ref_low === null ? -1e9 : r.ref_low, r.ref_high === null ? 1e9 : r.ref_high, 'hd-band--ok');
    });
  }

  // the line, then the marks
  const pts = rs.filter((r) => r.value !== null).map((r) => ({ r, px: x(btParse(r.date)), py: y(r.value) }));
  if (pts.length > 1) {
    g.append('path').attr('class', 'hd-bt-trace').attr('d', d3.line().x((p) => p.px).y((p) => p.py)(pts));
  }
  pts.forEach((p, i) => {
    const last = i === pts.length - 1;
    const tone = p.r.tone;
    let mark;
    if (p.r.qualifier) {
      // "more than" points up, "less than" points down
      const s = 5.5, up = p.r.qualifier === '>';
      mark = g.append('path').attr('d', up ? `M${p.px},${p.py - s}L${p.px + s},${p.py + s * 0.7}L${p.px - s},${p.py + s * 0.7}Z` : `M${p.px},${p.py + s}L${p.px + s},${p.py - s * 0.7}L${p.px - s},${p.py - s * 0.7}Z`);
    } else if (last) {
      mark = g.append('rect').attr('x', p.px - 4.5).attr('y', p.py - 4.5).attr('width', 9).attr('height', 9);
    } else if (tone === 'bad') {
      mark = g.append('path').attr('d', `M${p.px},${p.py - 5}L${p.px + 5},${p.py}L${p.px},${p.py + 5}L${p.px - 5},${p.py}Z`);
    } else {
      mark = g.append('circle').attr('cx', p.px).attr('cy', p.py).attr('r', 3.75);
    }
    mark.attr('class', `hd-bt-pt${last ? ' is-last' : ''}`).style('fill', tone === 'none' ? 'var(--color-fg-muted)' : tone === 'ok' ? 'var(--hd-c1)' : BT_TONE[tone]);
  });

  // hover: the nearest result in time
  const ring = g.append('circle').attr('class', 'hd-bt-ring').attr('r', 7.5).style('display', 'none');
  const tip = box.querySelector('.hd-tip');
  const overlay = svg.append('rect').attr('class', 'hd-overlay').attr('x', 0).attr('y', 0).attr('width', W).attr('height', H);
  const hide = () => { ring.style('display', 'none'); tip.classList.remove('is-on'); };
  const move = (ev) => {
    const [mx] = d3.pointer(ev, svg.node());
    const p = pts.reduce((a, b) => (Math.abs(b.px - mx) < Math.abs(a.px - mx) ? b : a));
    ring.style('display', null).attr('cx', p.px).attr('cy', p.py);
    btTip(box, tip, p.px, p.py - 4, btResultTip(p.r));
  };
  overlay.on('pointermove', move).on('pointerdown', move).on('pointerleave', (ev) => { if (ev.pointerType !== 'touch') hide(); });
};

dash.draw('bt-rows', (tbody) => {
  const st = btState('bloods_tests', 'bloods_results');
  if (st === 'loading') return;
  if (st !== 'ok') {
    const tr = document.createElement('tr');
    const td = document.createElement('td');
    td.colSpan = 4;
    td.className = 'hd-bt-empty';
    td.textContent = 'Failed to load';
    tr.append(td);
    tbody.replaceChildren(tr);
    return;
  }
  const group = tbody.dataset.group || 'other';
  const results = btRows('bloods_results');
  const byMarker = d3.group(results, (r) => r.marker);
  const xd = btDomain(results);
  const tests = btRows('bloods_tests').filter((t) => btInfo(t.marker).group === group)
    .sort((a, b) => btInfo(a.marker).order - btInfo(b.marker).order);
  d3.select(tbody).selectAll(':scope > tr:not(.hd-bt-row)').remove();
  const rows = d3.select(tbody).selectAll(':scope > tr.hd-bt-row').data(tests, (t) => t.marker).join((enter) => {
    const tr = enter.append('tr').attr('class', 'hd-bt-row');
    const th = tr.append('th').attr('scope', 'row').attr('class', 'hd-bt-test');
    th.append('span').attr('class', 'hd-bt-name');
    th.append('span').attr('class', 'hd-bt-about');
    const latest = tr.append('td').attr('class', 'hd-bt-latest');
    const val = latest.append('span').attr('class', 'hd-bt-value');
    val.append('span').attr('class', 'hd-bt-num');
    val.append('span').attr('class', 'hd-bt-unit');
    latest.append('span').attr('class', 'hd-bt-eq');
    latest.append('span').attr('class', 'hd-bt-when');
    const state = tr.append('td').attr('class', 'hd-bt-state');
    state.append('span').attr('class', 'hd-pill');
    state.append('span').attr('class', 'hd-bt-first');
    const box = tr.append('td').attr('class', 'hd-bt-hist').append('div').attr('class', 'hd-bt-spark');
    box.append('svg');
    box.append('div').attr('class', 'hd-tip');
    return tr;
  });
  rows.attr('data-bt-row', (t) => t.marker).attr('data-key', (t) => t.marker);
  rows.select('.hd-bt-name').text((t) => btInfo(t.marker).name);
  rows.select('.hd-bt-about').text((t) => btInfo(t.marker).about);
  const where = (t) => `marker=${btEnc(t.marker)}`;
  rows.select('.hd-bt-num').text((t) => t.latest).classed('is-text', (t) => t.latest_value === null)
    .attr('data-source', 'bloods_tests').attr('data-field', 'latest').attr('data-where', where);
  rows.select('.hd-bt-unit').text((t) => (t.latest_value !== null ? t.unit : ''));
  rows.select('.hd-bt-eq').text((t) => (t.latest_value !== null ? t.latest_eq || '' : ''));
  rows.select('.hd-bt-when').text((t) => t.latest_label).attr('data-source', 'bloods_tests').attr('data-field', 'latest_label').attr('data-where', where);
  rows.select('.hd-pill').attr('class', (t) => `hd-pill ${BT_PILL[t.tone] || ''}`).text((t) => t.status)
    .attr('data-source', 'bloods_tests').attr('data-field', 'status').attr('data-where', where);
  rows.select('.hd-bt-first').text((t) => (t.tests > 1 ? `First ${t.first}${t.first_eq ? ` (${t.first_eq})` : ''} in ${t.first_label}` : 'Tested once'));
  rows.each(function (t) { btSpark(this.querySelector('.hd-bt-spark'), t, byMarker.get(t.marker) || [], xd); });
  if (!tests.length) {
    const tr = document.createElement('tr');
    const td = document.createElement('td');
    td.colSpan = 4;
    td.className = 'hd-bt-empty';
    td.textContent = 'No results in this group yet';
    tr.append(td);
    tbody.append(tr);
  }
});

// the year labels over each block's small charts, on the same scale
dash.draw('bt-axis', (el) => {
  if (btState('bloods_results') !== 'ok') { el.replaceChildren(); return; }
  const xd = btDomain(btRows('bloods_results'));
  const W = Math.floor(el.clientWidth);
  if (!xd || W < 40) { el.replaceChildren(); return; }
  const x = d3.scaleUtc().domain(xd).range([6, W - 8]);
  const years = d3.utcYears(d3.utcYear.floor(xd[0]), xd[1]);
  el.replaceChildren(...years.map((d) => {
    const s = document.createElement('span');
    const from = Math.max(x(d), 0), to = Math.min(x(d3.utcYear.offset(d, 1)), W);
    s.textContent = String(d.getUTCFullYear());
    s.style.left = `${from}px`;
    s.style.width = `${Math.max(0, to - from)}px`;
    return s;
  }).filter((s) => parseFloat(s.style.width) >= 30));
});

// each block's line of status squares and its tally
dash.draw('bt-sum', (el) => {
  const st = btState('bloods_tests');
  if (st === 'loading') { el.classList.add('dash-skeleton'); return; }
  el.classList.remove('dash-skeleton');
  if (st !== 'ok') { el.textContent = '—'; return; }
  const tests = btRows('bloods_tests').filter((t) => btInfo(t.marker).group === el.dataset.group)
    .sort((a, b) => btInfo(a.marker).order - btInfo(b.marker).order);
  const keys = document.createElement('span');
  keys.className = 'hd-bt-keys';
  keys.setAttribute('aria-hidden', 'true');
  tests.forEach((t) => {
    const k = document.createElement('i');
    k.className = `hd-bt-key is-${t.tone}`;
    keys.append(k);
  });
  // a single test gives its own status; a group names what is out, or says nothing is
  const count = (tone) => tests.filter((t) => t.tone === tone);
  const parts = [];
  if (count('bad').length) parts.push(`${count('bad').length} outside the normal range`);
  const warn = count('warn');
  if (warn.length) parts.push(`${warn.length} ${new Set(warn.map((t) => t.status)).size === 1 ? warn[0].status.toLowerCase() : 'raised or above target'}`);
  const tally = tests.length === 1 ? tests[0].status.toLowerCase() : parts.length ? parts.join(', ') : 'nothing out of range';
  const text = document.createElement('span');
  text.textContent = tests.length ? `${tests.length} test${tests.length === 1 ? '' : 's'} · ${tally}` : 'No results yet';
  el.replaceChildren(keys, text);
});

// ======================= The whole record as a table =======================

dash.draw('bt-table', (tbody) => {
  if (btState('bloods_results') !== 'ok') { tbody.replaceChildren(); return; }
  const rows = btRows('bloods_results').slice()
    .sort((a, b) => d3.descending(a.date, b.date) || btInfo(a.marker).order - btInfo(b.marker).order);
  let prev = null;
  tbody.replaceChildren(...rows.map((r) => {
    const tr = document.createElement('tr');
    tr.dataset.key = `${btEnc(r.date)},${btEnc(r.marker)}`;
    const td = (text, cls) => { const t = document.createElement('td'); if (cls) t.className = cls; t.textContent = text; tr.append(t); return t; };
    const first = r.date !== prev;
    prev = r.date;
    if (first) tr.className = 'is-day';
    td(btDay(btParse(r.date)), first ? 'hd-bt-tdate' : 'hd-bt-tdate is-repeat');
    td(btInfo(r.marker).name, 'hd-td-test');
    td(r.text, 'hd-num');
    td(r.eq ? `${r.unit} (${r.eq})` : r.unit, 'hd-bt-tunit');
    td(r.range || '—', 'hd-bt-trange');
    const s = td('', 'hd-bt-tstatus');
    const pill = document.createElement('span');
    pill.className = `hd-pill ${BT_PILL[r.tone] || ''}`;
    pill.textContent = r.status;
    s.append(pill);
    return tr;
  }));
});

// ======================= Controls =======================

document.querySelectorAll('[data-bt-open]').forEach((b) => b.addEventListener('click', () => {
  const open = b.getAttribute('data-bt-open') === 'all';
  document.querySelectorAll('details.hd-bt-group').forEach((d) => { d.open = open; });
}));
// a block's small charts are drawn at their real width as it opens
document.querySelectorAll('details.hd-bt-group').forEach((d) => d.addEventListener('toggle', () => {
  if (d.open) { dash.draw('bt-rows'); dash.draw('bt-axis'); }
}));
// print every block open, then put them back
let btWasOpen = null;
window.addEventListener('beforeprint', () => {
  const blocks = [...document.querySelectorAll('details.hd-bt-group')];
  if (btWasOpen === null) btWasOpen = blocks.map((d) => d.open);
  blocks.forEach((d) => { d.open = true; });
});
window.addEventListener('afterprint', () => {
  if (btWasOpen === null) return;
  document.querySelectorAll('details.hd-bt-group').forEach((d, i) => { d.open = btWasOpen[i] ?? d.open; });
  btWasOpen = null;
});
