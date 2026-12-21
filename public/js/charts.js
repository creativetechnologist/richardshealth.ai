/* Chart helpers for Richard's health dashboard: line, bar, lane and spark charts drawn with d3.
   Everything here is drawn inside the element a drawing hands over. */
(function () {
  'use strict';
  const HD = (window.HD = window.HD || {});
  const SVGNS = 'http://www.w3.org/2000/svg';

  // ---------- parsing and formatting ----------
  const pDay = d3.utcParse('%Y-%m-%d');
  const pMonth = d3.utcParse('%Y-%m');
  HD.date = (s) => {
    if (s === null || s === undefined || s === '') return null;
    s = String(s);
    return s.length === 7 ? pMonth(s) : pDay(s.slice(0, 10));
  };
  HD.num = (v) => (v === null || v === undefined || v === '' || isNaN(+v) ? null : +v);
  HD.fDay = d3.utcFormat('%-d %b %Y');
  HD.fMonth = d3.utcFormat('%b %Y');
  HD.fMonthLong = d3.utcFormat('%B %Y');
  const NF = { n0: d3.format(',.0f'), n1: d3.format(',.1f'), n2: d3.format(',.2f') };
  HD.f0 = NF.n0; HD.f1 = NF.n1; HD.f2 = NF.n2;
  HD.fmt = (v, f) => {
    if (v === null || v === undefined || v === '') return '—';
    if (!f || f === 'text' || (typeof v === 'string' && isNaN(+v))) return String(v);
    return (NF[f] || NF.n1)(+v);
  };
  HD.motion = () => !(window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches);
  // Charts draw themselves in the first time, unless the page arrived already drawn (HD.still, set by the page shell
  // when build_pages.py baked the drawn page into it, 8 Dec 2026): then they stay put, so nothing moves on load.
  HD.intro = () => HD.motion() && !HD.still;
  HD.color = (i) => {
    const c = typeof dash !== 'undefined' && dash.colors;
    return c && c.length ? c[i % c.length] : ['#1f2e45', '#3577b8', '#e0663d', '#1e9e74', '#8593a6', '#8a6d00'][i % 6];
  };
  HD.bus = HD.bus || new EventTarget();
  HD.byMetric = (rows) => Object.fromEntries((rows || []).map((r) => [r.metric, r]));
  // HbA1c in mmol/mol as the average blood sugar it works out to, in mmol/L (6 Dec 2026): first to a percentage
  // (mmol/mol ÷ 10.929 + 2.15, the IFCC to NGSP master equation), then the ADAG study formula (1.59 × percentage − 2.59).
  HD.eag = (v) => (HD.num(v) === null ? null : Math.round((1.59 * (+v / 10.929 + 2.15) - 2.59) * 10) / 10);
  HD.eagText = (v) => (HD.eag(v) === null ? '' : `≈ ${HD.f1(HD.eag(v))} mmol/L`);
  // "HbA1c 61" in words from the NHS record gets its mmol/L beside it: "HbA1c 61 (≈ 9.7 mmol/L)", and a bracket
  // already there takes it in: "latest 31 (October 2026)" becomes "latest 31 (≈ 5.3 mmol/L, October 2026)".
  // "the 48 target" (in an HbA1c event) is an HbA1c too.
  HD.eagWords = (text) => {
    const s = String(text || '');
    if (!/HbA1c/.test(s)) return s;
    return s.replace(/\b(HbA1c (?:of |was |is )?|latest |the )(\d{2,3})\b( \((?!≈))?/g, (m, lead, n, br) => `${lead}${n} (${HD.eagText(n)}${br ? ', ' : ')'}`);
  };

  // status of several sources read together
  HD.status = (...ids) => {
    let st = 'ok';
    for (const id of ids) {
      const s = dash.data(id).status;
      if (s === 'loading') return 'loading';
      if (s !== 'ok') st = s;
    }
    return st;
  };

  // chart x-domain from the chart range control
  HD.domain = (period, opts) => {
    const range = dash.params().range || '3y';
    const key = { '1y': 'start_1y', '2y': 'start_2y', '3y': 'start_3y', all: 'start_all' }[range] || 'start_3y';
    let start = HD.date(period[key]);
    const end = d3.utcDay.offset(HD.date(period.asof), 1);
    if (opts && opts.min) {
      const m = HD.date(opts.min);
      if (m > start) start = m;
    }
    return [start, end];
  };

  // ---------- mounting, states and tooltips ----------
  HD.mount = (el) => {
    el.replaceChildren();
    const box = document.createElement('div');
    box.className = 'hd-viz';
    const svgNode = document.createElementNS(SVGNS, 'svg');
    svgNode.setAttribute('class', 'hd-svg');
    const tip = document.createElement('div');
    tip.className = 'hd-tip';
    box.append(svgNode, tip);
    el.append(box);
    const chart = { el, box, svg: d3.select(svgNode), tip, drawn: false, onSync: null };
    const onHover = (e) => { if (e.detail.src !== chart && chart.onSync) chart.onSync(e.detail.date); };
    HD.bus.addEventListener('hover', onHover);
    chart.destroy = () => HD.bus.removeEventListener('hover', onHover);
    return chart;
  };

  // true when the chart should draw; otherwise shows loading or a quiet failure
  HD.ready = (el, chart, st) => {
    if (st === 'ok') { el.classList.remove('dash-skeleton'); el.style.minHeight = '0px'; return true; }
    if (st === 'loading') { el.classList.add('dash-skeleton'); return false; }
    el.classList.remove('dash-skeleton');
    HD.message(chart, 'Failed to load');
    return false;
  };

  HD.message = (chart, text) => {
    chart.svg.selectAll('*').remove();
    chart.svg.attr('viewBox', null).attr('width', '100%').attr('height', 60);
    chart.svg.append('text').attr('class', 'hd-tick').attr('x', 0).attr('y', 30).text(text);
    chart.onSync = null;
  };

  HD.tipAt = (chart, px, py, content) => {
    const { tip, box } = chart;
    tip.replaceChildren();
    if (content.title) {
      const t = document.createElement('div');
      t.className = 'hd-tip__t';
      t.textContent = content.title;
      tip.append(t);
    }
    (content.rows || []).filter(Boolean).forEach((r) => {
      const row = document.createElement('div');
      row.className = 'hd-tip__r';
      const l = document.createElement('span');
      if (r.color) {
        const sw = document.createElement('i');
        sw.className = 'hd-sw';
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
    const bw = box.clientWidth, bh = box.clientHeight, tw = tip.offsetWidth, th = tip.offsetHeight;
    let x = px + 14;
    if (x + tw > bw) x = px - tw - 14;
    if (x < 0) x = Math.max(0, Math.min(bw - tw, px - tw / 2));
    let y = py - th - 14;
    if (y < 0) y = Math.min(py + 16, Math.max(0, bh - th));
    tip.style.left = `${Math.round(x)}px`;
    tip.style.top = `${Math.round(y)}px`;
  };
  HD.hideTip = (chart) => chart.tip.classList.remove('is-on');

  // ---------- small svg helpers ----------
  function measure(svg, texts, cls) {
    const g = svg.append('g').attr('opacity', 0);
    let w = 0;
    texts.forEach((t) => {
      const n = g.append('text').attr('class', cls).text(t).node();
      w = Math.max(w, n.getComputedTextLength());
    });
    g.remove();
    return w;
  }
  HD.measure = measure;
  const xFmt = (d) => (d3.utcMonth(d) < d ? HD.fDay(d) : d3.utcYear(d) < d ? d3.utcFormat('%b')(d) : d3.utcFormat('%Y')(d));
  function barPath(x, y, w, h, r) {
    if (h <= 0) return '';
    r = Math.max(0, Math.min(r, w / 2, h));
    return `M${x},${y + h}V${y + r}Q${x},${y} ${x + r},${y}H${x + w - r}Q${x + w},${y} ${x + w},${y + r}V${y + h}Z`;
  }
  let seq = 0;

  function drawXAxis(g, x, iw, yPos) {
    const n = Math.max(2, Math.floor(iw / 78));
    const ticks = x.ticks(n);
    const gx = g.append('g').attr('class', 'hd-axis').attr('transform', `translate(0,${yPos})`);
    gx.append('line').attr('x1', 0).attr('x2', iw).attr('y1', 0.5).attr('y2', 0.5);
    ticks.forEach((t) => {
      const px = x(t);
      gx.append('line').attr('x1', px).attr('x2', px).attr('y1', 0).attr('y2', 4);
      const anchor = px > iw - 18 ? 'end' : px < 14 ? 'start' : 'middle';
      gx.append('text').attr('class', 'hd-tick').attr('x', px).attr('y', 16).attr('text-anchor', anchor).text(xFmt(t));
    });
  }

  function drawYAxis(g, y, ticks, fmt, iw, show) {
    const [y0, y1] = y.domain();
    const gy = g.append('g').attr('class', 'hd-axis');
    ticks.forEach((t) => {
      if (t < Math.min(y0, y1) - 1e-9 || t > Math.max(y0, y1) + 1e-9) return;
      const py = Math.round(y(t)) + 0.5;
      gy.append('line').attr('class', 'hd-grid-line').attr('x1', 0).attr('x2', iw).attr('y1', py).attr('y2', py);
      if (show) gy.append('text').attr('class', 'hd-tick').attr('x', -8).attr('y', y(t)).attr('dy', '0.32em').attr('text-anchor', 'end').text(fmt(t));
    });
  }

  function drawVlines(g, x, xd, vlines, top, bottom, iw) {
    const vs = (vlines || []).filter((v) => v.d >= xd[0] && v.d <= xd[1]).sort((a, b) => a.d - b.d);
    const rows = [[], []];
    const free = (row, a, b) => rows[row].every(([s, e]) => b + 8 < s || a > e + 8);
    vs.forEach((v) => {
      const px = Math.round(x(v.d)) + 0.5;
      g.append('line').attr('class', 'hd-vline').attr('x1', px).attr('x2', px).attr('y1', top + 6).attr('y2', bottom);
      if (!v.label) return;
      const t = g.append('text').attr('class', 'hd-vline-label').text(v.label);
      const tw = t.node().getComputedTextLength();
      const options = [];
      if (px + 4 + tw <= iw + 6) options.push([px + 4, px + 4 + tw, 'start']);
      if (px - 4 - tw >= -4) options.push([px - 4 - tw, px - 4, 'end']);
      for (let row = 0; row < rows.length; row++) {
        const fit = options.find(([a, b]) => free(row, a, b));
        if (fit) {
          rows[row].push([fit[0], fit[1]]);
          t.attr('x', fit[2] === 'start' ? fit[0] : fit[1]).attr('text-anchor', fit[2]).attr('y', top + 4 + row * 12);
          return;
        }
      }
      t.remove();
    });
  }

  function animatePaths(sel) {
    sel.each(function () {
      const L = this.getTotalLength();
      if (!L) return;
      d3.select(this).attr('stroke-dasharray', `${L} ${L}`).attr('stroke-dashoffset', L)
        .transition().duration(1100).ease(d3.easeCubicOut).attr('stroke-dashoffset', 0)
        .on('end', function () { d3.select(this).attr('stroke-dasharray', null).attr('stroke-dashoffset', null); });
    });
  }

  // ---------- line chart (with optional bands, refs, event lines, labels and medicine lanes) ----------
  HD.line = (chart, cfg) => {
    const { el, svg } = chart;
    const W = Math.max(240, Math.floor(el.clientWidth || 600));
    const lanes = cfg.lanes && cfg.lanes.rows.length ? cfg.lanes : null;
    const rowH = lanes ? lanes.rowH || 32 : 0;
    const mainH = typeof cfg.height === 'function' ? cfg.height(W) : cfg.height || 260;
    const laneTop = lanes ? 28 : 0;
    const laneH = lanes ? lanes.rows.length * rowH : 0;
    const showX = cfg.xAxis !== false, showY = cfg.yAxis !== false;
    const H = mainH + (lanes ? laneTop + laneH + (showX ? 22 : 4) : 0);
    svg.selectAll('*').remove();
    svg.attr('viewBox', `0 0 ${W} ${H}`).attr('width', '100%').attr('height', H).attr('role', 'img');
    if (cfg.label) svg.attr('aria-label', cfg.label);

    const y = d3.scaleLinear().domain(cfg.y);
    if (cfg.yNice !== false) y.nice(cfg.yTicks || 5);
    const yTicks = cfg.yTickValues || y.ticks(cfg.yTicks || 5);
    const yFmt = cfg.yFormat || ((v) => d3.format(',')(v));
    const series = (cfg.series || []).filter((s) => s.points && s.points.length);
    const inX = (p) => p.d >= cfg.x[0] && p.d <= cfg.x[1];
    const lastIn = (s) => { const a = s.points.filter((p) => p.v !== null && inX(p)); return a[a.length - 1]; };
    const ends = series.filter((s) => s.end && lastIn(s));
    const left = showY ? Math.ceil(measure(svg, yTicks.map(yFmt), 'hd-tick')) + 10 : cfg.left ?? 2;
    const endW = ends.length ? Math.ceil(measure(svg, ends.map((s) => s.end(lastIn(s))), 'hd-end-label')) + 14 : 0;
    const hasVl = (cfg.vlines || []).some((v) => v.label && inX(v));
    const bandW = cfg.bandLabels === 'outside' ? Math.ceil(measure(svg, (cfg.bands || []).map((b) => b.label || ''), 'hd-band-label')) + 12 : 0;
    const m = { top: cfg.top ?? (hasVl ? 30 : 10), right: Math.max(cfg.right ?? 6, endW, bandW), left };
    const iw = Math.max(60, W - m.left - m.right);
    const ih = mainH - m.top - (lanes ? 6 : showX ? 22 : 4);
    const x = d3.scaleUtc().domain(cfg.x).range([0, iw]);
    y.range([ih, 0]);
    const [yMin, yMax] = y.domain();
    const g = svg.append('g').attr('transform', `translate(${m.left},${m.top})`);
    const id = `hdc${++seq}`;
    const defs = svg.append('defs');
    defs.append('clipPath').attr('id', id).append('rect').attr('x', -5).attr('y', -5).attr('width', iw + 10).attr('height', ih + 10);
    const axisY = lanes ? ih + 6 + laneTop + laneH : ih;

    // bands
    (cfg.bands || []).forEach((b) => {
      const top = Math.max(yMin, Math.min(yMax, b.y1)), bot = Math.max(yMin, Math.min(yMax, b.y0));
      if (top <= bot) return;
      const ty = y(top), hpx = y(bot) - y(top);
      g.append('rect').attr('class', b.cls).attr('x', 0).attr('width', iw).attr('y', ty).attr('height', hpx);
      if (b.label && cfg.bandLabels === 'outside' && hpx >= 11) {
        g.append('text').attr('class', 'hd-band-label').attr('x', iw + 8).attr('y', ty + hpx / 2).attr('dy', '0.32em').text(b.label);
      } else if (b.label && cfg.bandLabels !== 'outside' && hpx >= 15) {
        const lx = cfg.bandLabels === 'right' ? iw - 6 : 6;
        g.append('text').attr('class', 'hd-band-label').attr('x', lx).attr('text-anchor', cfg.bandLabels === 'right' ? 'end' : 'start').attr('y', ty + 12).text(b.label);
      }
    });
    drawYAxis(g, y, yTicks, yFmt, iw, showY);
    (cfg.refs || []).forEach((r) => {
      if (r.y < yMin || r.y > yMax) return;
      const py = Math.round(y(r.y)) + 0.5;
      g.append('line').attr('class', 'hd-ref').attr('x1', 0).attr('x2', iw).attr('y1', py).attr('y2', py);
      if (r.label) g.append('text').attr('class', 'hd-ref-label').attr('x', r.align === 'left' ? 4 : iw - 4).attr('text-anchor', r.align === 'left' ? 'start' : 'end').attr('y', py - 4).text(r.label);
    });
    drawVlines(g, x, cfg.x, cfg.vlines, -m.top, axisY, iw);

    // series
    const gs = g.append('g').attr('clip-path', `url(#${id})`);
    const withBreaks = (pts, gap) => {
      if (!gap) return pts;
      const out = [];
      pts.forEach((p, i) => {
        if (i && p.d - pts[i - 1].d > gap) out.push({ d: new Date((+p.d + +pts[i - 1].d) / 2), v: null });
        out.push(p);
      });
      return out;
    };
    series.forEach((s, si) => {
      const pts = s.points.filter((p) => p.v !== null);
      const linePts = withBreaks(pts, s.breakGap);
      const lineGen = d3.line().defined((p) => p.v !== null).x((p) => x(p.d)).y((p) => y(p.v));
      if (s.type === 'area') {
        const gid = `${id}g${si}`;
        const grad = defs.append('linearGradient').attr('id', gid).attr('x1', 0).attr('x2', 0).attr('y1', 0).attr('y2', 1);
        grad.append('stop').attr('offset', '0%').style('stop-color', s.color).style('stop-opacity', 0.32);
        grad.append('stop').attr('offset', '100%').style('stop-color', s.color).style('stop-opacity', 0.03);
        gs.append('path').attr('d', d3.area().defined((p) => p.v !== null).x((p) => x(p.d)).y0(ih).y1((p) => y(p.v))(linePts)).style('fill', `url(#${gid})`);
      }
      if (s.type === 'line' || s.type === 'area') {
        const path = gs.append('path').attr('d', lineGen(linePts)).attr('fill', 'none').style('stroke', s.color)
          .attr('stroke-width', s.width || 2).attr('stroke-linejoin', 'round').attr('stroke-linecap', 'round');
        if (s.dash) path.attr('stroke-dasharray', s.dash); else path.classed('hd-anim', true);
        if (s.opacity) path.attr('opacity', s.opacity);
      }
      if (s.type === 'range') {
        pts.forEach((p) => {
          if (p.v2 === null || p.v2 === undefined) return;
          gs.append('line').attr('x1', x(p.d)).attr('x2', x(p.d)).attr('y1', y(p.v)).attr('y2', y(p.v2))
            .style('stroke', s.color).attr('stroke-width', s.width || 2).attr('stroke-linecap', 'round').attr('opacity', s.opacity ?? 0.35);
        });
      }
      if (s.dots) {
        const hollow = (p) => (s.hollow ? s.hollow(p) : false);
        gs.append('g').attr('class', 'hd-dots').attr('data-op', s.opacity ?? 1).selectAll('circle').data(pts).join('circle')
          .attr('cx', (p) => x(p.d)).attr('cy', (p) => y(p.v)).attr('r', (p) => (typeof s.dots === 'function' ? s.dots(p) : s.dots))
          .style('fill', (p) => (hollow(p) ? 'var(--hd-surface)' : s.color))
          .style('stroke', (p) => (hollow(p) ? s.color : 'var(--hd-surface)'))
          .attr('stroke-width', (p) => (hollow(p) ? 2 : s.dotStroke ?? 1))
          .attr('opacity', s.opacity ?? 1);
      }
    });

    // labels on points
    (cfg.labels || []).forEach((l) => {
      if (!l || l.d < cfg.x[0] || l.d > cfg.x[1]) return;
      const px = x(l.d), py = y(l.v);
      // dot: 'square' draws the page's "now" marker, the square from the logo
      if (l.dot === 'square') g.append('rect').attr('x', px - 5).attr('y', py - 5).attr('width', 10).attr('height', 10).style('fill', l.color).style('stroke', 'var(--hd-surface)').attr('stroke-width', 2);
      else if (l.dot) g.append('circle').attr('cx', px).attr('cy', py).attr('r', 4).style('fill', l.color).style('stroke', 'var(--hd-surface)').attr('stroke-width', 2);
      const t = g.append('text').attr('class', 'hd-point-label').text(l.text);
      const tw = t.node().getComputedTextLength();
      let tx = px, anchor = 'middle', ty = l.pos === 'below' ? py + 18 : py - 10;
      if (l.pos === 'left') { anchor = 'end'; tx = px - 9; ty = py + 4; }
      if (l.pos === 'right') { anchor = 'start'; tx = px + 9; ty = py + 4; }
      if (anchor === 'middle') {
        if (px - tw / 2 < 0) { anchor = 'start'; tx = Math.max(0, px - 4); }
        else if (px + tw / 2 > iw) { anchor = 'end'; tx = Math.min(iw, px + 4); }
      }
      if (ty < -m.top + 10) ty = py + 18;
      t.attr('x', tx).attr('y', ty).attr('text-anchor', anchor);
    });

    // end labels with leaders, kept apart
    const items = ends.map((s) => { const p = lastIn(s); return { s, p, y: y(p.v), text: s.end(p) }; }).sort((a, b) => a.y - b.y);
    for (let i = 1; i < items.length; i++) if (items[i].y - items[i - 1].y < 14) items[i].y = items[i - 1].y + 14;
    items.forEach((it) => {
      const px = x(it.p.d);
      if (iw - px > 6) g.append('line').attr('x1', px + 5).attr('x2', iw + 4).attr('y1', y(it.p.v)).attr('y2', it.y).style('stroke', it.s.color).attr('stroke-width', 1).attr('stroke-dasharray', '1 3').attr('opacity', 0.8);
      g.append('text').attr('class', 'hd-end-label').attr('x', iw + 8).attr('y', it.y).attr('dy', '0.32em').text(it.text);
    });

    // medicine lanes under the main plot, sharing its time axis
    const laneHits = [];
    if (lanes) {
      const ly = ih + 6 + laneTop;
      g.append('text').attr('class', 'hd-panel-title').attr('x', 0).attr('y', ly - 10).text(lanes.title || '');
      const gl = g.append('g').attr('transform', `translate(0,${ly})`);
      lanes.rows.forEach((row, i) => {
        const ry = i * rowH;
        gl.append('rect').attr('class', 'hd-lane-track').attr('x', 0).attr('width', iw).attr('y', ry + 14).attr('height', 14).attr('rx', 1);
        gl.append('text').attr('class', 'hd-lane-label').attr('x', 0).attr('y', ry + 10).text(row.label);
        row.segments.forEach((sg) => {
          const a = Math.max(0, x(sg.d0)), b = Math.min(iw, x(sg.d1));
          if (b - a < 1) return;
          gl.append('rect').attr('x', a).attr('width', Math.max(3, b - a - 1)).attr('y', ry + 14).attr('height', 14).attr('rx', 1).style('fill', sg.color);
          if (sg.text) {
            const t = gl.append('text').attr('class', 'hd-lane-dose').attr('x', a + 8).attr('y', ry + 24.5).text(sg.text);
            if (t.node().getComputedTextLength() > b - a - 14) t.remove();
          }
          laneHits.push({ a, b, top: ly + ry, bottom: ly + ry + rowH, sg, row });
        });
        if (row.stopped && row.stopped >= cfg.x[0] && row.stopped <= cfg.x[1]) {
          const sx = x(row.stopped);
          const t = gl.append('text').attr('class', 'hd-lane-note').attr('x', sx + 6).attr('y', ry + 25).text('stopped');
          if (sx + 6 + t.node().getComputedTextLength() > iw) t.attr('x', sx - 6).attr('text-anchor', 'end').attr('y', ry + 10);
        }
      });
    }
    if (showX) drawXAxis(g, x, iw, axisY);

    // hover: crosshair, focus rings, tooltip, and a synced line on the other time charts
    const fullH = lanes ? axisY : ih;
    const cross = g.append('line').attr('class', 'hd-cross').attr('y1', 0).attr('y2', fullH).style('display', 'none');
    const syncL = g.append('line').attr('class', 'hd-sync').attr('y1', 0).attr('y2', fullH).style('display', 'none');
    const focus = g.append('g');
    const hs = series.filter((s) => s.hover !== false && s.type !== 'range').map((s) => ({ s, pts: s.points.filter((p) => p.v !== null && inX(p)).sort((a, b) => a.d - b.d) })).filter((h) => h.pts.length);
    const bis = d3.bisector((p) => p.d).center;
    const overlay = g.append('rect').attr('class', 'hd-overlay').attr('x', 0).attr('y', 0).attr('width', iw).attr('height', fullH);
    const hide = () => {
      cross.style('display', 'none');
      focus.selectAll('*').remove();
      HD.hideTip(chart);
      HD.bus.dispatchEvent(new CustomEvent('hover', { detail: { date: null, src: chart } }));
    };
    const move = (ev) => {
      const [mx, my] = d3.pointer(ev, g.node());
      if (lanes && my > ih + 6) {
        const hit = laneHits.find((h) => my >= h.top && my <= h.bottom && mx >= h.a - 2 && mx <= h.b + 2);
        focus.selectAll('*').remove();
        cross.style('display', null).attr('x1', mx).attr('x2', mx);
        if (hit && lanes.tip) HD.tipAt(chart, m.left + mx, m.top + hit.top, lanes.tip(hit.sg, hit.row));
        else HD.hideTip(chart);
        HD.bus.dispatchEvent(new CustomEvent('hover', { detail: { date: x.invert(mx), src: chart } }));
        return;
      }
      if (!hs.length) return;
      const date = x.invert(mx);
      const hits = hs.map(({ s, pts }) => { const p = pts[Math.max(0, Math.min(pts.length - 1, bis(pts, date)))]; return { s, p, dist: Math.abs(p.d - date) }; });
      const best = hits.reduce((a, b) => (b.dist < a.dist ? b : a));
      const near = hits.filter((h) => h === best || Math.abs(h.p.d - best.p.d) <= (h.s.gap || 0));
      const px = x(best.p.d);
      cross.style('display', null).attr('x1', px).attr('x2', px);
      focus.selectAll('*').remove();
      near.forEach((h) => focus.append('circle').attr('class', 'hd-focus').attr('cx', x(h.p.d)).attr('cy', y(h.p.v)).attr('r', 5).style('fill', h.s.color));
      const content = cfg.tip ? cfg.tip(near, best) : { title: HD.fDay(best.p.d), rows: near.map((h) => ({ label: h.s.label, value: h.s.fmt ? h.s.fmt(h.p.v) : HD.f1(h.p.v), color: h.s.color })) };
      HD.tipAt(chart, m.left + px, m.top + y(best.p.v), content);
      HD.bus.dispatchEvent(new CustomEvent('hover', { detail: { date: best.p.d, src: chart } }));
    };
    overlay.on('pointermove', move).on('pointerdown', move).on('pointerleave', (ev) => { if (ev.pointerType !== 'touch') hide(); });
    chart.onSync = (date) => {
      if (!date || date < cfg.x[0] || date > cfg.x[1]) { syncL.style('display', 'none'); return; }
      syncL.style('display', null).attr('x1', x(date)).attr('x2', x(date));
    };

    if (!chart.drawn && HD.intro() && cfg.animate) {
      animatePaths(gs.selectAll('path.hd-anim'));
      gs.selectAll('.hd-dots').each(function () {
        const op = +this.getAttribute('data-op');
        d3.select(this).attr('opacity', 0).transition().delay(450).duration(600).attr('opacity', op);
      });
    }
    chart.drawn = true;
    return { x, y, iw, ih, m };
  };

  // ---------- monthly bar chart, single or stacked ----------
  HD.bars = (chart, cfg) => {
    const { el, svg } = chart;
    const W = Math.max(240, Math.floor(el.clientWidth || 600));
    const H = typeof cfg.height === 'function' ? cfg.height(W) : cfg.height || 260;
    svg.selectAll('*').remove();
    svg.attr('viewBox', `0 0 ${W} ${H}`).attr('width', '100%').attr('height', H).attr('role', 'img');
    if (cfg.label) svg.attr('aria-label', cfg.label);
    const keys = cfg.keys;
    const total = (d) => d3.sum(keys, (k) => d[k.key] || 0);
    const data = cfg.data.filter((d) => d3.utcMonth.offset(d.d, 1) > cfg.x[0] && d.d < cfg.x[1]);
    const maxV = Math.max(d3.max(data, total) || 0, ...(cfg.refs || []).map((r) => r.y * 1.05));
    const y = d3.scaleLinear().domain([0, maxV || 1]).nice(cfg.yTicks || 4);
    const yTicks = y.ticks(cfg.yTicks || 4);
    const yFmt = cfg.yFormat || ((v) => d3.format(',')(v));
    const hasVl = (cfg.vlines || []).some((v) => v.label && v.d >= cfg.x[0] && v.d <= cfg.x[1]);
    const m = { top: hasVl ? 30 : 12, right: 8, bottom: 22, left: Math.ceil(measure(svg, yTicks.map(yFmt), 'hd-tick')) + 10 };
    const iw = Math.max(60, W - m.left - m.right), ih = H - m.top - m.bottom;
    const x = d3.scaleUtc().domain(cfg.x).range([0, iw]);
    y.range([ih, 0]);
    const g = svg.append('g').attr('transform', `translate(${m.left},${m.top})`);
    drawYAxis(g, y, yTicks, yFmt, iw, true);
    const id = `hdc${++seq}`;
    const clip = svg.append('defs').append('clipPath').attr('id', id).append('rect').attr('x', 0).attr('width', iw).attr('y', -2).attr('height', ih + 2);
    const gb = g.append('g').attr('class', 'hd-bars').attr('clip-path', `url(#${id})`);
    const geo = [];
    data.forEach((d) => {
      const x0 = x(d.d), x1 = x(d3.utcMonth.offset(d.d, 1));
      const a = Math.max(0, x0), b = Math.min(iw, x1);
      if (b - a < 1) return;
      const gap = x1 - x0 > 9 ? 2 : 1;
      const bw = Math.max(1, b - a - gap);
      const grp = gb.append('g').attr('class', 'hd-bar');
      const segs = keys.map((k) => ({ k, v: d[k.key] || 0 })).filter((s) => s.v > 0);
      let acc = 0;
      segs.forEach((s, i) => {
        const yTop = y(acc + s.v), yBot = y(acc) - (i > 0 ? 2 : 0);
        const top = i === segs.length - 1;
        grp.append('path').attr('d', top ? barPath(a + gap / 2, yTop, bw, yBot - yTop, 0.5) : `M${a + gap / 2},${yTop}h${bw}V${yBot}h${-bw}Z`)
          .style('fill', s.k.color).attr('opacity', d.partial ? 0.42 : 1);
        acc += s.v;
      });
      geo.push({ d, a, b, grp, top: y(total(d)) });
    });
    (cfg.refs || []).forEach((r) => {
      const py = Math.round(y(r.y)) + 0.5;
      g.append('line').attr('class', 'hd-ref').attr('x1', 0).attr('x2', iw).attr('y1', py).attr('y2', py);
      if (r.label) g.append('text').attr('class', 'hd-ref-label').attr('x', 4).attr('y', py - 4).text(r.label);
    });
    drawVlines(g, x, cfg.x, cfg.vlines, -m.top, ih, iw);
    drawXAxis(g, x, iw, ih);
    const syncL = g.append('line').attr('class', 'hd-sync').attr('y1', 0).attr('y2', ih).style('display', 'none');
    const overlay = g.append('rect').attr('class', 'hd-overlay').attr('x', 0).attr('y', 0).attr('width', iw).attr('height', ih);
    const hide = () => {
      gb.classed('is-hovering', false);
      geo.forEach((o) => o.grp.classed('is-hot', false));
      HD.hideTip(chart);
      HD.bus.dispatchEvent(new CustomEvent('hover', { detail: { date: null, src: chart } }));
    };
    const move = (ev) => {
      const [mx] = d3.pointer(ev, g.node());
      const o = geo.find((q) => mx >= q.a && mx < q.b) || null;
      if (!o) { hide(); return; }
      gb.classed('is-hovering', true);
      geo.forEach((q) => q.grp.classed('is-hot', q === o));
      HD.tipAt(chart, m.left + (o.a + o.b) / 2, m.top + o.top, cfg.tip(o.d));
      HD.bus.dispatchEvent(new CustomEvent('hover', { detail: { date: d3.utcDay.offset(o.d.d, 14), src: chart } }));
    };
    overlay.on('pointermove', move).on('pointerdown', move).on('pointerleave', (ev) => { if (ev.pointerType !== 'touch') hide(); });
    chart.onSync = (date) => {
      if (!date || date < cfg.x[0] || date > cfg.x[1]) { syncL.style('display', 'none'); return; }
      syncL.style('display', null).attr('x1', x(date)).attr('x2', x(date));
    };
    if (!chart.drawn && HD.intro() && cfg.animate) {
      clip.attr('y', ih).attr('height', 0).transition().duration(900).ease(d3.easeCubicOut).attr('y', -2).attr('height', ih + 2);
    }
    chart.drawn = true;
  };

  // ---------- sparkline ----------
  HD.spark = (el, pts, opts = {}) => {
    el.replaceChildren();
    if (!pts || pts.length < 2) return;
    const W = Math.max(60, Math.floor(el.clientWidth || 160));
    const H = opts.height || 30;
    const svg = d3.select(el).append('svg').attr('viewBox', `0 0 ${W} ${H}`).attr('width', '100%').attr('height', H).attr('aria-hidden', 'true');
    const x = d3.scaleUtc().domain(opts.x || d3.extent(pts, (p) => p.d)).range([2, W - 5]);
    const ext = d3.extent(pts, (p) => p.v);
    const pad = (ext[1] - ext[0]) * 0.14 || 1;
    const y = d3.scaleLinear().domain([ext[0] - pad, ext[1] + pad]).range([H - 4, 4]);
    const curve = opts.step ? d3.curveStepAfter : d3.curveLinear;
    const color = opts.color || HD.color(0);
    svg.append('path').attr('d', d3.line().x((p) => x(p.d)).y((p) => y(p.v)).curve(curve)(pts)).attr('fill', 'none').style('stroke', color).attr('stroke-width', 1.75).attr('stroke-linejoin', 'round');
    const l = pts[pts.length - 1];
    svg.append('circle').attr('cx', x(l.d)).attr('cy', y(l.v)).attr('r', 3).style('fill', color).style('stroke', 'var(--hd-surface)').attr('stroke-width', 1.5);
  };
})();
