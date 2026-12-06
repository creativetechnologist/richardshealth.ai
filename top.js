/* Top bar (6 Dec 2026): one slim row with the latest figures, who is signed in, from the site app (/api/me), and links to the data status
   and each figure's section. The comments page tells this bar when someone signs in, changes their name or signs out
   (the hd:me event). Without the site app (a local preview with only serve.py), the account part stays hidden. */

// The latest figures for the top bar, each with when it is from.
dash.calc('top_latest', {
  title: 'Top bar: the latest figures',
  description: 'Weight: the latest Withings Scale reading, and the kilograms lost from the heaviest reading since the story starts (as in the weight figures). HbA1c: the latest NHS result and the average blood sugar it works out to, in mmol/L: first to a percentage (mmol/mol ÷ 10.929 + 2.15, the IFCC to NGSP master equation), then the ADAG study formula (1.59 × percentage − 2.59), with the band (under 42 non-diabetic, 42 to 47 raised, 48 and over the diabetes range). Blood pressure: the latest home reading (that day’s average), to the nearest whole number. Sleep: time asleep (deep, REM and light sleep) on the latest night, cleaned as in the sleep chart. Steps and lowest heart rate: the latest whole day (today is left out until it is over). Workouts: how many, and their total time, in the 7 days up to the latest day of data. “Today” and “yesterday” are UK days.',
  inputs: ['withings', 'body_kpis', 'clinical_kpis', 'home_bp', 'sleep', 'activity', 'workouts', 'heart', 'period'],
  fn: (withings, body, clinical, homeBp, sleep, activity, workouts, heart, period) => {
    const p = period[0];
    if (!p) return [];
    const num = (v) => (v === null || v === undefined || v === '' ? null : +v);
    const parse = d3.utcParse('%Y-%m-%d'), iso = d3.utcFormat('%Y-%m-%d'), short = d3.utcFormat('%-d %b');
    const today = new Intl.DateTimeFormat('en-CA', { timeZone: 'Europe/London', year: 'numeric', month: '2-digit', day: '2-digit' }).format(new Date());
    const yesterday = iso(d3.utcDay.offset(parse(today), -1));
    const when = (d) => (!d ? null : d === today ? 'today' : d === yesterday ? 'yesterday' : short(parse(d)));
    const latest = (rows, field) => rows.filter((r) => num(r[field]) !== null).reduce((a, b) => (!a || b.date > a.date ? b : a), null);
    const hm = (hours) => {
      const m = Math.round(hours * 60);
      return m < 60 ? `${m} min` : `${Math.floor(m / 60)}h ${String(m % 60).padStart(2, '0')}m`;
    };
    const r1 = (v) => Math.round(v * 10) / 10;
    const out = {};

    const w = HD.byMetric(body).weight, scale = latest(withings, 'weight_kg');
    if (w) Object.assign(out, { weight: w.now, weight_when: scale ? when(scale.date) : null, lost: w.delta_abs, peak: w.base, peak_when: w.base_label });

    const h = HD.byMetric(clinical).hba1c;
    if (h && num(h.now) !== null) {
      const pct = +h.now / 10.929 + 2.15;
      Object.assign(out, { hba1c: +h.now, eag: r1(1.59 * pct - 2.59), hba1c_band: +h.now < 42 ? 'non-diabetic range' : +h.now < 48 ? 'raised, below the diabetes range' : 'diabetes range' });
    }

    const bp = latest(homeBp, 'systolic');
    if (bp) Object.assign(out, { bp: `${Math.round(+bp.systolic)}/${Math.round(+bp.diastolic)}`, bp_when: when(bp.date) });

    // as in the sleep chart: stages that add up to more than the time in bed are scaled back to fit it, and nights under 3 hours in bed are left out
    const night = sleep.map((r) => {
      const inBed = +r.in_bed_h, aw = +r.awake_h || 0, de = +r.deep_h || 0, re = +r.rem_h || 0, li = +r.light_h || 0;
      const total = aw + de + re + li, k = total > inBed * 1.02 && total > 0 ? inBed / total : 1;
      return { date: r.date, inBed, asleep: (de + re + li) * k };
    }).filter((n) => n.inBed >= 3).reduce((a, b) => (!a || b.date > a.date ? b : a), null);
    if (night) Object.assign(out, { sleep: hm(night.asleep), sleep_when: night.date === today ? 'last night' : `night to ${short(parse(night.date))}` });

    const day = latest(activity, 'steps');
    if (day) Object.assign(out, { steps: +day.steps, steps_when: when(day.date) });

    const from = iso(d3.utcDay.offset(parse(p.asof), -6));
    const week = workouts.filter((r) => r.date >= from && r.date <= p.asof);
    const n = week.length;
    Object.assign(out, { workouts: hm(d3.sum(week, (r) => num(r.duration_min)) / 60), workouts_when: n ? `${n} workout${n === 1 ? '' : 's'} in the last 7 days` : 'No workouts in the last 7 days' });

    const hr = latest(heart, 'hr_low');
    if (hr) Object.assign(out, { hr: +hr.hr_low, hr_when: when(hr.date) });

    return [out];
  },
});

// Each figure's hover text says when it is from: data-tip with {field} names from top_latest.
dash.draw('top-tip', (el) => {
  const s = dash.data('top_latest');
  const row = s.status === 'ok' && Array.isArray(s.data) ? s.data[0] : null;
  if (!row) { el.removeAttribute('title'); return; }
  const text = el.dataset.tip.replace(/\{(\w+)\}/g, (m, k) => (row[k] === null || row[k] === undefined ? '' : String(row[k])));
  el.title = text.charAt(0).toUpperCase() + text.slice(1);
});

(() => {
  const bar = document.querySelector('.hd-top');
  if (!bar) return;
  const slot = bar.querySelector('[data-top-me]');
  const ACCOUNT = '/comments/account';

  // open a comments address in place, as the comments page's own links do (pages.js and comments.js take it from there)
  const openComments = (path) => {
    if (!window.HD_ROUTES) { location.href = path; return; }
    try { history.pushState({ hdPage: 'comments' }, '', path); } catch (e) { location.href = path; return; }
    window.dispatchEvent(new PopStateEvent('popstate', { state: { hdPage: 'comments' } }));
  };
  const inPlace = (e) => !(e.button !== 0 || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey);

  const link = (cls, text) => {
    const a = document.createElement('a');
    a.href = ACCOUNT;
    if (cls) a.className = cls;
    if (text) a.textContent = text;
    a.addEventListener('click', (e) => { if (inPlace(e)) { e.preventDefault(); openComments(ACCOUNT); } });
    return a;
  };

  const paint = (me) => {
    if (!slot) return;
    if (!me) { slot.hidden = true; slot.replaceChildren(); return; }
    if (!me.signed_in) {
      slot.replaceChildren(link('hd-top__signin', 'Sign in'));
    } else {
      const name = me.display_name || me.email || 'Your account';
      const a = link('', '');
      a.title = 'Your account';
      const avatar = document.createElement('span');
      avatar.className = 'hd-top__avatar';
      avatar.setAttribute('aria-hidden', 'true');
      avatar.textContent = (name.trim()[0] || '?').toUpperCase();
      const label = document.createElement('span');
      label.className = 'hd-top__name';
      label.textContent = name;
      a.append(avatar, label);
      a.setAttribute('aria-label', `Your account: signed in as ${name}`);
      const out = document.createElement('button');
      out.type = 'button';
      out.className = 'hd-top__btn';
      out.textContent = 'Sign out';
      out.addEventListener('click', async () => {
        out.disabled = true;
        try {
          const res = await fetch('/api/auth/sign-out', { method: 'POST', credentials: 'same-origin', cache: 'no-store', headers: { Accept: 'application/json', 'X-Requested-With': 'richardshealth' } });
          if (!res.ok) throw new Error(String(res.status));
          location.reload(); // every part of the page, the comments included, starts again signed out
        } catch (e) {
          out.disabled = false;
          out.textContent = 'Sign out (try again)';
        }
      });
      slot.replaceChildren(a, out);
    }
    slot.hidden = false;
  };

  document.addEventListener('hd:me', (e) => paint(e.detail || null));
  fetch('/api/me', { credentials: 'same-origin', cache: 'no-store', headers: { Accept: 'application/json', 'X-Requested-With': 'richardshealth' } })
    .then((res) => (res.ok ? res.json() : null))
    .then((me) => { if (me && typeof me.signed_in === 'boolean') paint(me); })
    .catch(() => { /* no site app: leave the account part hidden */ });

  // a figure (or "Updated"), or a link to a dashboard section on another page (the Withings Scale, Oura Ring and
  // NHS App pages, 6 Dec 2026), opens the dashboard at that section, as the menu's own section links do.
  // Those links' href is /#section, so they work without JavaScript too.
  document.addEventListener('click', (e) => {
    const a = e.target.closest('a[data-top-jump]');
    if (!a || !inPlace(e)) return;
    const hash = (a.getAttribute('href') || '').replace(/^[^#]*/, '');
    const menuLink = hash && document.querySelector(`.hd-side__sub a[href="${hash}"]`);
    if (!menuLink) return;
    e.preventDefault();
    menuLink.click();
  });

  // where the figures don't fit they scroll sideways: fade whichever edge has more to see, with an arrow to click
  // there for a mouse (a keyboard reaches each figure with Tab, and a touch screen swipes)
  const strip = bar.querySelector('.hd-top__stats');
  if (strip) {
    const box = document.createElement('div');
    box.className = 'hd-top__strip';
    strip.before(box);
    box.append(strip);
    ['left', 'right'].forEach((dir) => {
      const b = document.createElement('button');
      b.type = 'button';
      b.className = `hd-top__nudge hd-top__nudge--${dir}`;
      b.tabIndex = -1;
      b.setAttribute('aria-hidden', 'true');
      b.innerHTML = '<svg viewBox="0 0 24 24"><path d="m9.5 6 6 6-6 6"/></svg>';
      b.addEventListener('click', () => strip.scrollBy({ left: (dir === 'right' ? 1 : -1) * strip.clientWidth * 0.8, behavior: HD.motion() ? 'smooth' : 'auto' }));
      box.append(b);
    });
    const edges = () => {
      const max = strip.scrollWidth - strip.clientWidth;
      const left = strip.scrollLeft > 2, right = strip.scrollLeft < max - 2;
      const more = left && right ? 'both' : left ? 'left' : right ? 'right' : '';
      if (strip.dataset.more !== more) { strip.dataset.more = more; box.dataset.more = more; }
    };
    strip.addEventListener('scroll', edges, { passive: true });
    if ('ResizeObserver' in window) {
      const ro = new ResizeObserver(edges);
      ro.observe(strip);
      strip.querySelectorAll('li').forEach((li) => ro.observe(li));
    }
    edges();
  }
})();
