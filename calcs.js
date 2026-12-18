/* Richard's health dashboard: calculations. Each one shows its formula in Sources. */

// ======================= Glucose-lowering medicines =======================
// 18 Dec 2026. Remission of type 2 diabetes is judged against every glucose-lowering medicine (2021 international
// consensus, and Diabetes UK), including ones taken for weight. So this list is the NHS record's diabetes medicines
// plus any medicine in medicines.csv marked lowers_glucose = yes: Mounjaro, which is prescribed outside the NHS and
// so isn't in the record. A start or stop given as a month (2026-05) counts from the 1st and is shown as a month.
HD.glucoseMeds = (nhs, list) => {
  const isMonth = (v) => /^\d{4}-\d{2}$/.test(v || '');
  const day = (v) => (isMonth(v) ? `${v}-01` : v || '');
  const record = (nhs || []).filter((m) => m.purpose === 'Type 2 diabetes').map((m) => ({ ...m, own: false }));
  const own = (list || []).filter((m) => m.lowers_glucose === 'yes').map((m) => ({
    medicine: m.health_name || m.name,
    purpose: 'Weight loss (it also lowers blood sugar)',
    dose: [m.strength, (m.form || '').toLowerCase()].filter(Boolean).join(' '),
    start: day(m.started), end: day(m.stopped), start_month: isMonth(m.started), end_month: isMonth(m.stopped),
    start_note: 'Not in the NHS record', end_note: !m.stopped && m.status_note ? `Now: ${m.status_note}` : '',
    status_note: m.status_note || '', own: true,
  }));
  return [...record, ...own];
};

// ======================= Calculations =======================

dash.calc('period', {
  title: 'Reporting period',
  description: 'The latest day of Withings Scale or activity data, and the start of the 1, 2 and 3-year windows that end on it (the charts show the last three years). The story starts on 1 November 2023 and stays there: the headline figures, the first year of activity and the milestones count from it, so they keep their baseline as time goes on.',
  inputs: ['withings', 'activity'],
  fn: (withings, activity) => {
    const last = [...withings, ...activity].reduce((m, r) => (r.date > m ? r.date : m), '');
    if (!last) return [];
    // Fixed 29 Nov 2026. Before then the headline figures used the rolling three-year window, which would have
    // dropped the peak weight (31 May 2024) on 31 May 2027 and made the weight lost shrink from then on.
    const storyStart = '2023-11-01';
    const parse = d3.utcParse('%Y-%m-%d'), iso = d3.utcFormat('%Y-%m-%d'), mon = d3.utcFormat('%b %Y');
    // a whole number of years back, by the calendar, so 29 February becomes 1 March rather than a date that doesn't exist
    const back = (years) => iso(d3.utcYear.offset(parse(last), -years));
    return [{
      asof: last, asof_label: d3.utcFormat('%-d %B %Y')(parse(last)),
      start_3y: back(3), start_2y: back(2), start_1y: back(1), start_all: '2021-01-01',
      story_start: storyStart, story_year1_end: iso(d3.utcYear.offset(parse(storyStart), 1)),
      label: `${mon(parse(storyStart))} to ${mon(parse(last))}`,
    }];
  },
});

dash.calc('body_kpis', {
  title: 'Body headline figures',
  description: 'The latest Withings Scale reading against the heaviest since the story starts (1 November 2023), and body composition from the first and last 60 days of body-fat readings since then.',
  inputs: ['withings', 'period'],
  fn: (withings, period) => {
    const p = period[0];
    if (!p) return [];
    const num = (v) => (v === null || v === undefined || v === '' ? null : +v);
    const rows = withings.map((r) => ({ date: r.date, w: num(r.weight_kg), bmi: num(r.bmi), bf: num(r.body_fat_pct), lean: num(r.lean_mass_kg) }))
      .filter((r) => r.w).sort((a, b) => d3.ascending(a.date, b.date));
    const win = rows.filter((r) => r.date >= p.story_start);
    if (!win.length) return [];
    const parse = d3.utcParse('%Y-%m-%d'), iso = d3.utcFormat('%Y-%m-%d'), day = d3.utcFormat('%-d %b %Y'), mon = d3.utcFormat('%b %Y');
    const shift = (s, n) => iso(d3.utcDay.offset(parse(s), n));
    const r1 = (v) => Math.round(v * 10) / 10;
    const last = rows[rows.length - 1];
    const lastB = rows.filter((r) => r.bmi).pop();
    const peak = win.reduce((a, b) => (b.w > a.w ? b : a));
    const h2 = d3.median(rows.filter((r) => r.bmi), (r) => r.w / r.bmi);
    const cls = (b) => (b < 18.5 ? 'Underweight' : b < 25 ? 'Healthy weight' : b < 30 ? 'Overweight' : b < 35 ? 'Obese (class I)' : b < 40 ? 'Obese (class II)' : 'Obese (class III)');
    const bf = win.filter((r) => r.bf !== null && r.lean !== null);
    const first = bf.filter((r) => r.date <= shift(bf[0].date, 60));
    const recent = bf.filter((r) => r.date >= shift(bf[bf.length - 1].date, -60));
    const span = (a) => {
      const d0 = parse(a[0].date), d1 = parse(a[a.length - 1].date);
      if (mon(d0) === mon(d1)) return mon(d0);
      return d0.getUTCFullYear() === d1.getUTCFullYear() ? `${d3.utcFormat('%b')(d0)} to ${mon(d1)}` : `${mon(d0)} to ${mon(d1)}`;
    };
    const fat = (r) => (r.w * r.bf) / 100;
    const row = (metric, now, base, extra) => ({
      metric, now, base, delta_abs: now === null || base === null ? null : r1(Math.abs(base - now)),
      delta_dir: base === null ? null : now < base ? 'down' : now > base ? 'up' : 'flat',
      pct: null, now_date: null, base_date: null, now_label: null, base_label: null, now_class: null, base_class: null, ...extra,
    });
    const weightLost = d3.mean(first, (r) => r.w) - d3.mean(recent, (r) => r.w);
    const fatLost = d3.mean(first, fat) - d3.mean(recent, fat);
    return [
      row('weight', r1(last.w), r1(peak.w), { pct: Math.round(((peak.w - last.w) / peak.w) * 100), now_date: day(parse(last.date)), base_date: day(parse(peak.date)), now_label: mon(parse(last.date)), base_label: mon(parse(peak.date)), base_month: d3.utcFormat('%B %Y')(parse(peak.date)) }),
      row('bmi', r1(lastB.bmi), r1(peak.bmi), { now_class: cls(lastB.bmi), base_class: cls(peak.bmi), now_date: day(parse(lastB.date)), base_label: mon(parse(peak.date)) }),
      row('body_fat', r1(d3.mean(recent, (r) => r.bf)), r1(d3.mean(first, (r) => r.bf)), { now_label: span(recent), base_label: span(first) }),
      row('fat_mass', r1(d3.mean(recent, fat)), r1(d3.mean(first, fat)), { now_label: span(recent), base_label: span(first) }),
      row('lean_mass', r1(d3.mean(recent, (r) => r.lean)), r1(d3.mean(first, (r) => r.lean)), { now_label: span(recent), base_label: span(first) }),
      row('fat_share', Math.round((fatLost / weightLost) * 100), null),
      row('height', Math.round(Math.sqrt(h2) * 100) / 100, null),
    ];
  },
});

dash.calc('clinical_kpis', {
  title: 'Clinical headline figures',
  description: 'First and latest NHS results for HbA1c (with the average blood sugar each works out to, in mmol/L), clinic blood pressure (the lower of the first visit’s two readings), cholesterol, liver and alcohol, and how many glucose-lowering medicines were taken when the story starts (1 November 2023) and now: the NHS record’s diabetes medicines plus Mounjaro, which is prescribed outside the NHS. The remission test is due 3 months after the last of them stops, so there is no date while one is still taken.',
  inputs: ['nhs_results', 'nhs_medicines', 'period', 'med_list'],
  fn: (results, medicines, period, medList) => {
    const p = period[0];
    if (!p) return [];
    const parse = d3.utcParse('%Y-%m-%d'), mon = d3.utcFormat('%b %Y'), day = d3.utcFormat('%-d %b %Y');
    const r1 = (v) => Math.round(v * 10) / 10;
    const series = (marker) => results.filter((r) => r.marker === marker && r.value !== null && r.value !== '')
      .map((r) => ({ date: r.date, v: +r.value, v2: r.value_2 === null || r.value_2 === '' ? null : +r.value_2, setting: r.setting }))
      .sort((a, b) => d3.ascending(a.date, b.date));
    const row = (metric, now, base, extra) => ({
      metric, now, base, now_2: null, base_2: null, delta_abs: now === null || base === null ? null : r1(Math.abs(base - now)), delta_abs_2: null,
      delta_dir: now === null || base === null ? null : now < base ? 'down' : now > base ? 'up' : 'flat',
      now_label: null, base_label: null, now_class: null, extra: null, ...extra,
    });
    const firstLast = (marker, metric, more) => {
      const s = series(marker);
      if (!s.length) return null;
      const a = s[0], b = s[s.length - 1];
      return row(metric, b.v, a.v, { base_label: mon(parse(a.date)), now_label: mon(parse(b.date)), ...(more ? more(b) : {}) });
    };
    const out = [];
    // HbA1c bands: under 42 non-diabetic, 42 to 47 raised, 48 and over diabetes range
    // with each one's average blood sugar in mmol/L (HD.eag), shown beside it wherever an HbA1c is quoted
    out.push(firstLast('HbA1c', 'hba1c', (b) => ({ eag_now: HD.eag(b.v), eag_base: HD.eag(series('HbA1c')[0].v), now_class: b.v < 42 ? 'Non-diabetic range' : b.v < 48 ? 'Raised, below the diabetes range' : 'Diabetes range' })));
    const clinic = series('Blood pressure').filter((r) => r.setting === 'Clinic');
    if (clinic.length) {
      const a = clinic.filter((r) => r.date === clinic[0].date).reduce((x, y) => (y.v < x.v ? y : x));
      const b = clinic[clinic.length - 1];
      out.push(row('bp', b.v, a.v, { now_2: b.v2, base_2: a.v2, delta_abs_2: Math.abs(a.v2 - b.v2), base_label: mon(parse(a.date)), now_label: mon(parse(b.date)), now_class: `Latest clinic reading, ${mon(parse(b.date))}` }));
    }
    out.push(firstLast('Cholesterol ratio', 'chol_ratio'));
    out.push(firstLast('Non-HDL cholesterol', 'non_hdl'));
    out.push(firstLast('HDL cholesterol', 'hdl'));
    out.push(firstLast('ALT (liver)', 'alt'));
    out.push(firstLast('Ferritin', 'ferritin'));
    out.push(firstLast('Alcohol', 'alcohol'));
    const smoking = results.find((r) => r.marker === 'Smoking');
    out.push(row('smoking', null, null, { now_class: smoking ? smoking.note : null }));
    // Glucose-lowering medicines (metric id kept as diabetes_meds so older links and pages still find it)
    const glu = HD.glucoseMeds(medicines, medList);
    const on = (d) => glu.filter((m) => (!m.start || m.start <= d) && (!m.end || m.end > d));
    const names = (rows) => [...new Set(rows.map((m) => m.medicine))];
    const now = on(p.asof);
    const latest = (rows) => rows.reduce((m, r) => (r.end && r.end > (m ? m.end : '') ? r : m), null);
    const lastStop = latest(glu), recordStop = latest(glu.filter((m) => !m.own));
    const fEnd = (m) => (m.end_month ? mon : day)(parse(m.end));
    out.push(row('diabetes_meds', names(now).length, names(on(p.story_start)).length, {
      base_label: mon(parse(p.story_start)),
      now_label: lastStop ? fEnd(lastStop) : null,
      now_class: now.length ? names(now).map((n) => { const m = now.find((x) => x.medicine === n); return m.status_note ? `${n}, ${m.status_note}` : n; }).join('; ')
        : lastStop ? `Last stopped ${fEnd(lastStop)}` : null,
      taking: now.length ? names(now).join(' and ') : null,
      record_stop: recordStop ? recordStop.end : null, record_stop_label: recordStop ? fEnd(recordStop) : null,
      record_stop_name: recordStop ? recordStop.medicine : null,
      extra: now.length || !lastStop ? null : (lastStop.end_month ? mon : day)(d3.utcMonth.offset(parse(lastStop.end), 3)),
    }));
    return out.filter(Boolean);
  },
});

dash.calc('activity_kpis', {
  title: 'Activity headline figures',
  description: 'Daily averages in the first 12 months from the start of the story (1 November 2023) against the last 12 months, the best day for steps, and workout totals.',
  inputs: ['activity', 'workouts', 'period'],
  fn: (activity, workouts, period) => {
    const p = period[0];
    if (!p) return [];
    const num = (v) => (v === null || v === undefined || v === '' ? null : +v);
    const parse = d3.utcParse('%Y-%m-%d'), day = d3.utcFormat('%-d %b %Y'), mon = d3.utcFormat('%b %Y');
    const firstYear = activity.filter((r) => r.date >= p.story_start && r.date < p.story_year1_end);
    const lastYear = activity.filter((r) => r.date >= p.start_1y && r.date <= p.asof);
    const avg = (rows, k) => d3.mean(rows, (r) => num(r[k]));
    const r1 = (v) => Math.round(v * 10) / 10, r2 = (v) => Math.round(v * 100) / 100;
    const row = (metric, now, base, raw, extra) => ({
      metric, now, base, now_2: null, ratio: raw && raw[1] ? r1(raw[0] / raw[1]) : null,
      delta_abs: base === null ? null : r2(Math.abs(now - base)), delta_dir: base === null ? null : now > base ? 'up' : now < base ? 'down' : 'flat',
      now_label: null, base_label: null, extra: null, ...extra,
    });
    const pair = (k) => [avg(lastYear, k), avg(firstYear, k)];
    const steps = pair('steps'), dist = pair('distance_km'), floors = pair('flights'), speed = pair('walking_speed_kmh'), stride = pair('step_length_cm');
    const big = (rows) => rows.filter((r) => num(r.steps) >= 10000).length; // days at or over 10,000 steps
    const best = activity.reduce((a, b) => (num(b.steps) > num(a.steps) ? b : a));
    const hours = d3.sum(workouts, (r) => num(r.duration_min)) / 60;
    const km = d3.sum(workouts, (r) => num(r.distance_km) || 0);
    const firstWorkout = d3.min(workouts, (r) => r.date);
    return [
      row('steps', Math.round(steps[0]), Math.round(steps[1]), steps),
      row('distance', r1(dist[0]), r1(dist[1]), dist),
      row('flights', r1(floors[0]), r1(floors[1]), floors),
      row('days_10k', big(lastYear), big(firstYear), [big(lastYear), big(firstYear)]),
      row('walking_speed', r2(speed[0]), r2(speed[1]), speed),
      row('step_length', r1(stride[0]), r1(stride[1]), stride),
      row('best_day', num(best.steps), null, null, { now_2: r1(num(best.distance_km)), now_label: day(parse(best.date)) }),
      row('workouts', workouts.length, null, null, { now_2: Math.round(hours), extra: Math.round(km), base_label: firstWorkout ? mon(parse(firstWorkout)) : null }),
    ];
  },
});

dash.calc('recovery_kpis', {
  title: 'Sleep and recovery headline figures',
  description: 'Lowest daily heart rate and breathing rate in the first and last 30 days of Oura Ring data and the best month, and median time asleep in the first and last 90 nights, cleaned as in the sleep chart.',
  inputs: ['heart', 'sleep'],
  fn: (heart, sleep) => {
    const num = (v) => (v === null || v === undefined || v === '' ? null : +v);
    const parse = d3.utcParse('%Y-%m-%d'), iso = d3.utcFormat('%Y-%m-%d'), day = d3.utcFormat('%-d %b %Y'), mon = d3.utcFormat('%b %Y');
    const shift = (s, n) => iso(d3.utcDay.offset(parse(s), n));
    const r1 = (v) => Math.round(v * 10) / 10;
    const row = (metric, now, base, extra) => ({ metric, now, base, delta_abs: r1(Math.abs(base - now)), delta_dir: now < base ? 'down' : now > base ? 'up' : 'flat', extra: null, extra_label: null, base_label: null, ...extra });
    const edges = (rows, k) => {
      const a = rows.filter((r) => num(r[k]) !== null).sort((x, y) => d3.ascending(x.date, y.date));
      const f = a[0].date, l = a[a.length - 1].date;
      const months = d3.rollups(a, (v) => ({ n: v.length, m: d3.mean(v, (r) => +r[k]) }), (r) => r.date.slice(0, 7)).filter(([, s]) => s.n >= 20);
      const lowest = months.reduce((x, y) => (y[1].m < x[1].m ? y : x));
      return { first: d3.mean(a.filter((r) => r.date < shift(f, 30)), (r) => +r[k]), last: d3.mean(a.filter((r) => r.date > shift(l, -30)), (r) => +r[k]), lowest, start: f };
    };
    if (!heart.length) return [];
    const hr = edges(heart, 'hr_low');
    const br = edges(heart, 'resp_rate');
    // sleep: nights whose stages add up to more than the time in bed (duplicated records) are scaled back to fit it
    const nights = sleep.map((r) => {
      const inBed = +r.in_bed_h, aw = +r.awake_h || 0, de = +r.deep_h || 0, re = +r.rem_h || 0, li = +r.light_h || 0;
      const total = aw + de + re + li, k = total > inBed * 1.02 && total > 0 ? inBed / total : 1;
      return { date: r.date, inBed, asleep: (de + re + li) * k };
    }).filter((n) => n.inBed >= 3).sort((a, b) => d3.ascending(a.date, b.date));
    const med = (a) => d3.median(a, (n) => n.asleep);
    return [
      row('hr_low', r1(hr.last), r1(hr.first), { extra: r1(hr.lowest[1].m), extra_label: mon(parse(`${hr.lowest[0]}-01`)), base_label: day(parse(hr.start)) }),
      row('resp', r1(br.last), r1(br.first), { extra: r1(br.lowest[1].m), extra_label: mon(parse(`${br.lowest[0]}-01`)), base_label: day(parse(br.start)) }),
      row('sleep', r1(med(nights.slice(-90))), r1(med(nights.slice(0, 90))), { base_label: day(parse(nights[0].date)) }),
    ];
  },
});

dash.calc('body_monthly', {
  title: 'Withings Scale readings by month',
  description: 'Monthly averages of weight and body fat, and the fat mass (weight × body fat %) and lean mass they give.',
  inputs: ['withings'],
  fn: (withings) => {
    const r1 = (v) => Math.round(v * 10) / 10;
    const rows = withings.filter((r) => r.weight_kg !== null && r.weight_kg !== '');
    return d3.rollups(rows, (v) => {
      const bf = v.filter((r) => r.body_fat_pct !== null && r.body_fat_pct !== '' && r.lean_mass_kg !== null && r.lean_mass_kg !== '');
      return {
        weight: r1(d3.mean(v, (r) => +r.weight_kg)),
        body_fat_pct: bf.length ? r1(d3.mean(bf, (r) => +r.body_fat_pct)) : null,
        fat_kg: bf.length ? r1(d3.mean(bf, (r) => (r.weight_kg * r.body_fat_pct) / 100)) : null,
        lean_kg: bf.length ? r1(d3.mean(bf, (r) => +r.lean_mass_kg)) : null,
        readings: v.length,
      };
    }, (r) => r.date.slice(0, 7)).map(([month, s]) => ({ month, ...s })).sort((a, b) => d3.ascending(a.month, b.month));
  },
});

dash.calc('activity_monthly', {
  title: 'Activity by month',
  description: 'Average per day in each month: steps, walking distance, floors climbed, walking speed and step length, with the days counted and how many had the Oura ring adding steps.',
  inputs: ['activity'],
  fn: (activity) => {
    const num = (v) => (v === null || v === undefined || v === '' ? null : +v);
    const mean = (v, k) => { const a = v.map((r) => num(r[k])).filter((x) => x !== null); return a.length ? d3.mean(a) : null; };
    const round = (v, n) => (v === null ? null : Math.round(v * 10 ** n) / 10 ** n);
    return d3.rollups(activity, (v) => ({
      steps: round(mean(v, 'steps'), 0), distance_km: round(mean(v, 'distance_km'), 2), flights: round(mean(v, 'flights'), 1),
      walking_speed_kmh: round(mean(v, 'walking_speed_kmh'), 2), step_length_cm: round(mean(v, 'step_length_cm'), 1),
      days: v.length, ring_days: v.filter((r) => r.step_source === 'phone+ring').length,
    }), (r) => r.date.slice(0, 7)).map(([month, s]) => ({ month, ...s })).sort((a, b) => d3.ascending(a.month, b.month));
  },
});

dash.calc('workouts_monthly', {
  title: 'Workouts by month',
  description: 'Sessions, hours and kilometres per month, with hours grouped into walks and hikes, other activity Oura detected, cycling and swimming, and gym and cardio.',
  inputs: ['workouts'],
  fn: (workouts) => {
    const group = (t) => (t === 'Walk' || t === 'Hiking' ? 'walk' : t === 'Other' ? 'other' : /Cycling|Swim/.test(t) ? 'ride_swim' : 'gym');
    return d3.rollups(workouts, (v) => {
      const hours = (g) => Math.round(d3.sum(v.filter((r) => group(r.type) === g), (r) => +r.duration_min) / 6) / 10;
      return { sessions: v.length, walk_h: hours('walk'), other_h: hours('other'), ride_swim_h: hours('ride_swim'), gym_h: hours('gym'), km: Math.round(d3.sum(v, (r) => +r.distance_km || 0)) };
    }, (r) => r.date.slice(0, 7)).map(([month, s]) => ({ month, ...s })).sort((a, b) => d3.ascending(a.month, b.month));
  },
});

dash.calc('heart_monthly', {
  title: 'Heart and breathing by month',
  description: 'Monthly averages of the lowest daily heart rate and the nightly breathing rate from the Oura ring.',
  inputs: ['heart'],
  fn: (heart) => {
    const r1 = (v) => (v === undefined || v === null ? null : Math.round(v * 10) / 10);
    const ok = (v) => v !== null && v !== undefined && v !== '';
    return d3.rollups(heart, (v) => ({
      hr_low: r1(d3.mean(v.filter((r) => ok(r.hr_low)), (r) => +r.hr_low)),
      resp_rate: r1(d3.mean(v.filter((r) => ok(r.resp_rate)), (r) => +r.resp_rate)),
      days: v.length,
    }), (r) => r.date.slice(0, 7)).map(([month, s]) => ({ month, ...s })).sort((a, b) => d3.ascending(a.month, b.month));
  },
});

dash.calc('sleep_monthly', {
  title: 'Sleep by month',
  description: 'Average hours a night asleep and in deep, REM and light sleep. Nights whose stages add up to more than the time in bed (duplicated Oura records) are scaled back to fit it; nights under 3 hours in bed are left out.',
  inputs: ['sleep'],
  fn: (sleep) => {
    const nights = sleep.map((r) => {
      const inBed = +r.in_bed_h, aw = +r.awake_h || 0, de = +r.deep_h || 0, re = +r.rem_h || 0, li = +r.light_h || 0;
      const total = aw + de + re + li, k = total > inBed * 1.02 && total > 0 ? inBed / total : 1;
      return { month: r.date.slice(0, 7), inBed, deep: de * k, rem: re * k, light: li * k };
    }).filter((n) => n.inBed >= 3);
    const r2 = (v) => Math.round(v * 100) / 100;
    return d3.rollups(nights, (v) => ({
      deep_h: r2(d3.mean(v, (n) => n.deep)), rem_h: r2(d3.mean(v, (n) => n.rem)), light_h: r2(d3.mean(v, (n) => n.light)),
      asleep_h: r2(d3.mean(v, (n) => n.deep + n.rem + n.light)), in_bed_h: r2(d3.mean(v, (n) => n.inBed)), nights: v.length,
    }), (n) => n.month).map(([month, s]) => ({ month, ...s })).sort((a, b) => d3.ascending(a.month, b.month));
  },
});

dash.calc('milestones', {
  title: 'Milestones',
  description: 'Events from the NHS record, plus milestones worked out from the readings: the peak weight, the first reading under each 10 kg mark and each BMI boundary, the first day over 10,000 steps, the best day, when the Oura Ring started, and each blood test that came back into its normal range.',
  inputs: ['nhs_events', 'withings', 'heart', 'activity', 'period', 'bloods_results'],
  fn: (events, withings, heart, activity, period, bloods) => {
    const p = period[0];
    if (!p) return [];
    const f1 = d3.format('.1f'), f2 = d3.format('.2f'), f0 = d3.format(',');
    const key = /lowest on record|no diabetes medication|last NHS diabetes medicine|Goal set/;
    const highlight = /HbA1c|stopped|Goal set|lost in|Baseline/;
    const out = events.map((e) => ({ date: e.date, category: e.category, title: HD.eagWords(e.title), detail: HD.eagWords(e.detail || ''), source: 'NHS App record', key: key.test(e.title), highlight: highlight.test(e.title) && e.category !== 'Prevention' }));
    const w = withings.filter((r) => r.weight_kg !== null && r.weight_kg !== '' && r.date >= p.story_start)
      .map((r) => ({ date: r.date, w: +r.weight_kg, bmi: r.bmi === null || r.bmi === '' ? null : +r.bmi })).sort((a, b) => d3.ascending(a.date, b.date));
    if (w.length) {
      const peak = w.reduce((a, b) => (b.w > a.w ? b : a));
      out.push({ date: peak.date, category: 'Body', title: `Peak weight: ${f1(peak.w)} kg`, detail: peak.bmi ? `BMI ${f1(peak.bmi)}` : '', source: 'Withings Scale', key: true, highlight: true });
      const after = w.filter((r) => r.date > peak.date);
      [130, 120, 110, 100].forEach((t) => {
        const r = after.find((x) => x.w < t);
        if (r) out.push({ date: r.date, category: 'Body', title: `First reading under ${t} kg`, detail: `${f2(r.w)} kg`, source: 'Withings Scale', key: t === 100, highlight: t === 100 || t === 120 });
      });
      [[30, 'BMI out of the obese range'], [25, 'BMI into the healthy range']].forEach(([b, title]) => {
        const r = after.find((x) => x.bmi !== null && x.bmi < b);
        if (r) out.push({ date: r.date, category: 'Body', title, detail: `BMI ${f1(r.bmi)} at ${f1(r.w)} kg`, source: 'Withings Scale', key: b === 25, highlight: true });
      });
    }
    const firstOura = d3.min(heart, (r) => r.date);
    if (firstOura) out.push({ date: firstOura, category: 'Activity', title: 'Oura Ring starts tracking', detail: 'Heart rate, breathing, sleep and extra steps', source: 'Oura Ring', key: false, highlight: false });
    const win = activity.filter((r) => r.date >= p.story_start);
    const ten = win.find((r) => +r.steps >= 10000);
    if (ten) out.push({ date: ten.date, category: 'Activity', title: 'First 10,000-step day', detail: `${f0(+ten.steps)} steps`, source: 'iPhone', key: false, highlight: false });
    if (win.length) {
      const best = win.reduce((a, b) => (+b.steps > +a.steps ? b : a));
      out.push({ date: best.date, category: 'Activity', title: `Most steps in a day: ${f0(+best.steps)}`, detail: `${f1(+best.distance_km)} km walked`, source: 'iPhone and Oura Ring', key: false, highlight: true });
    }
    // a blood test back inside its normal range after one or more results outside it (HbA1c has its own events above)
    d3.groups((bloods || []).filter((r) => r.marker !== 'HbA1c'), (r) => r.marker).forEach(([marker, rs]) => {
      let run = 0;
      rs.forEach((r) => {
        if (r.tone === 'bad') { run += 1; return; }
        if (r.tone === 'ok' && run) {
          out.push({ date: r.date, category: 'Clinical', title: `${marker} back in the normal range`, detail: `${r.text} ${r.unit}, normal range ${r.range}, after ${run} result${run === 1 ? '' : 's'} outside it`, source: 'NHS App test results', key: false, highlight: true });
        }
        if (r.tone !== 'none') run = 0;
      });
    });
    return out.filter((e) => e.date >= p.story_start).sort((a, b) => d3.ascending(a.date, b.date));
  },
});

dash.calc('coverage', {
  title: 'What each source covers',
  description: 'First and last month and the number of rows in each attached file.',
  inputs: ['withings', 'activity', 'heart', 'sleep', 'workouts', 'home_bp', 'nhs_results', 'nhs_medicines', 'nhs_conditions', 'nhs_events'],
  fn: (withings, activity, heart, sleep, workouts, home_bp, nhs_results, nhs_medicines, nhs_conditions, nhs_events) => {
    const mon = d3.utcFormat('%b %Y'), parse = d3.utcParse('%Y-%m-%d');
    const row = (source, what, rows, dates) => {
      const d = rows.flatMap(dates || ((r) => [r.date])).filter(Boolean).sort();
      return { source, what, first: d.length ? mon(parse(d[0])) : '', last: d.length ? mon(parse(d[d.length - 1])) : '', rows: rows.length };
    };
    return [
      row('Withings Scale', 'Weight, BMI, body fat and lean mass', withings),
      row('iPhone and Oura Ring', 'Steps, walking distance, floors, walking speed and step length', activity),
      row('Oura Ring: heart', 'Daily lowest, average and highest heart rate; breathing rate', heart),
      row('Oura Ring: sleep', 'Time in bed, awake and in each sleep stage', sleep),
      row('Oura Ring and Peloton', 'Workouts', workouts),
      row('Apple Health', 'Home blood pressure readings', home_bp),
      row('NHS App: results', 'Blood, urine and clinic measurements', nhs_results),
      row('NHS App: medicines', 'Repeat medicines and doses', nhs_medicines, (r) => [r.start, r.end]),
      row('NHS App: conditions', 'Conditions and how they are managed', nhs_conditions, () => []),
      row('NHS App: events', 'Reviews, treatments and vaccines', nhs_events),
    ];
  },
});
