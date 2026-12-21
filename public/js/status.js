/* Richard's Health: the Data status section and the refresh line in the masthead.
   Data: freshness (freshness.csv, written each morning by the daily refresh on Richard's Mac). */

// ======================= Calculations =======================

dash.calc('freshness_status', {
  title: 'Data status: how current each kind of data is',
  description: 'For each kind of data: the latest day it holds and when its file last changed on the dashboard, in UK time. Data on a daily schedule (steps and heart rate a day behind the refresh, sleep up to the refresh day) is up to date when it reaches that day and otherwise counts the days it is behind. The phone export is behind when its latest hour is more than 6 hours before the refresh. The rest change only when there is something new, so they show how long ago the latest was.',
  inputs: ['freshness'],
  fn: (freshness) => {
    const zone = 'Europe/London';
    const ymd = new Intl.DateTimeFormat('en-CA', { timeZone: zone, year: 'numeric', month: '2-digit', day: '2-digit' });
    const hm = new Intl.DateTimeFormat('en-GB', { timeZone: zone, hour: '2-digit', minute: '2-digit', hourCycle: 'h23' });
    const stamp = new Intl.DateTimeFormat('en-GB', { timeZone: zone, day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit', hourCycle: 'h23' });
    const parseDay = d3.utcParse('%Y-%m-%d'), fDay = d3.utcFormat('%-d %b %Y'), fShort = d3.utcFormat('%-d %b');
    const days = (a, b) => Math.round((Date.parse(`${b}T00:00:00Z`) - Date.parse(`${a}T00:00:00Z`)) / 864e5);
    const today = ymd.format(new Date());
    return freshness.map((r) => {
      const checked = r.checked_at ? new Date(r.checked_at) : null;
      const checkedDay = checked ? ymd.format(checked) : null;
      const lag = r.expect_lag_days === null || r.expect_lag_days === undefined || r.expect_lag_days === '' ? null : +r.expect_lag_days;
      const latest = r.latest || '';
      const hourly = /^\d{4}-\d{2}-\d{2} \d{2}:\d{2}$/.test(latest);
      let status = 'No data', tone = 'bad', behind = null, ago = null;
      if (latest && hourly && checked) {
        // hours between the end of the latest hour received and the refresh, both in UK time
        const gap = (Date.parse(`${checkedDay}T${hm.format(checked)}:00Z`) - Date.parse(`${latest.replace(' ', 'T')}:00Z`)) / 36e5 - 1;
        behind = gap > 6 ? Math.floor(gap) : 0;
        status = behind ? `${behind} hours behind` : 'Up to date';
        tone = behind ? 'warn' : 'good';
      } else if (latest && lag !== null && checkedDay) {
        behind = Math.max(0, days(latest, checkedDay) - lag);
        status = behind ? `${behind} day${behind === 1 ? '' : 's'} behind` : 'Up to date';
        tone = !behind ? 'good' : behind === 1 ? 'warn' : 'bad';
      } else if (latest) {
        ago = days(latest, today);
        status = ago <= 0 ? 'Today' : ago === 1 ? 'Yesterday' : `${ago} days ago`;
        tone = 'none';
      }
      return {
        id: r.id, data_type: r.data_type, source: r.source, note: r.note || '', latest,
        latest_label: !latest ? '—' : hourly ? `${fShort(parseDay(latest.slice(0, 10)))}, ${latest.slice(11)}` : fDay(parseDay(latest)),
        updated_label: r.updated_at ? stamp.format(new Date(r.updated_at)) : '—',
        status, tone, behind, days_ago: ago,
      };
    });
  },
});

dash.calc('refresh_run', {
  title: 'Last dashboard refresh',
  description: 'When the daily refresh last checked the data (UK time), whether that was today, and how many kinds of data are behind schedule. The refresh runs on the first hourly sync after 08:00 while the Mac is awake, so a refresh missing before 09:00 is not yet late.',
  inputs: ['freshness', 'freshness_status'],
  fn: (freshness, status) => {
    const zone = 'Europe/London';
    const ymd = new Intl.DateTimeFormat('en-CA', { timeZone: zone, year: 'numeric', month: '2-digit', day: '2-digit' });
    const stamp = new Intl.DateTimeFormat('en-GB', { timeZone: zone, day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit', hourCycle: 'h23' });
    const hourNow = +new Intl.DateTimeFormat('en-GB', { timeZone: zone, hour: '2-digit', hourCycle: 'h23' }).format(new Date());
    const days = (a, b) => Math.round((Date.parse(`${b}T00:00:00Z`) - Date.parse(`${a}T00:00:00Z`)) / 864e5);
    const at = freshness.map((r) => r.checked_at).filter(Boolean).sort().pop();
    if (!at) return [];
    const since = days(ymd.format(new Date(at)), ymd.format(new Date()));
    return [{
      checked_at: at,
      checked_label: stamp.format(new Date(at)),
      state: since <= 0 ? 'ok' : since === 1 && hourNow < 9 ? 'due' : 'late',
      days_since: since,
      behind: status.filter((s) => s.tone === 'warn' || s.tone === 'bad').length,
    }];
  },
});

// ======================= Table =======================

dash.draw('status-rows', (tbody) => {
  const s = dash.data('freshness_status');
  if (s.status !== 'ok' || !Array.isArray(s.data)) { tbody.replaceChildren(); return; }
  const tones = { good: 'is-good', warn: 'is-warn', bad: 'is-bad', none: 'is-none' };
  tbody.replaceChildren(...s.data.map((r) => {
    const tr = document.createElement('tr');
    tr.dataset.key = r.id;
    const td = (text, cls) => { const t = document.createElement('td'); if (cls) t.className = cls; if (text !== null) t.textContent = text; tr.append(t); return t; };
    const first = td(r.data_type, 'hd-td-test');
    if (r.note) { const n = document.createElement('span'); n.className = 'hd-status-note'; n.textContent = r.note; first.append(n); }
    td(null).append(HD.sourceLinks(r.source));
    td(r.latest_label, 'hd-nowrap');
    td(r.updated_label, 'hd-nowrap');
    const st = td(null);
    const pill = document.createElement('span');
    pill.className = `hd-pill ${tones[r.tone] || ''}`;
    pill.textContent = r.status;
    st.append(pill);
    return tr;
  }));
});

// ======================= Which sentences show =======================

dash.onData(() => {
  const s = dash.data('refresh_run');
  const run = s.status === 'ok' && Array.isArray(s.data) && s.data[0] ? s.data[0] : null;
  document.querySelectorAll('[data-run]').forEach((el) => { el.hidden = !run || el.dataset.run !== run.state; });
  document.querySelectorAll('[data-behind]').forEach((el) => { el.hidden = !run || el.dataset.behind !== (run.behind ? 'some' : 'none'); });
});

// "So far today" was removed before the site went public (23 Nov 2026): hourly figures gave away the daily routine.

// the masthead link scrolls to the section, as the section bar does
document.querySelectorAll('a.hd-jump').forEach((a) => a.addEventListener('click', (e) => {
  const t = document.getElementById(a.getAttribute('href').slice(1));
  if (!t) return;
  e.preventDefault();
  t.scrollIntoView({ behavior: HD.motion() ? 'smooth' : 'auto', block: 'start' });
  dash.setLink(t.id);
}));
