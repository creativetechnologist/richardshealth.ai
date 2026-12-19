/* Richard's Health: the Medications section. Medicines, where they come from, orders and prices.
   Data: med_list (medicines.csv), med_orders (medicine_orders.csv) and med_photos (thumbnails), all from the
   Medicines folder on Richard's Mac and refreshed once a day. */

// Fixed references: a pack due to run out within this many days is flagged; the order the groups appear in
const MED_SOON_DAYS = 14;
const MED_GROUPS = ['Prescription', 'Sleep', 'Vitamins and minerals', 'Other supplements', 'Hayfever and allergy', 'Pain, colds and flu'];

const medN = (v) => (v === null || v === undefined || v === '' || Number.isNaN(+v) ? null : +v);
const medRowsOf = (id) => (Array.isArray(dash.data(id).data) ? dash.data(id).data : []);
const medDay = (iso) => (iso ? d3.utcFormat('%-d %b %Y')(new Date(`${iso}T00:00:00Z`)) : '—');
const medMoney = (v) => (medN(v) === null ? '—' : d3.format(',.2f')(medN(v)));
const medEl = (tag, cls, text) => {
  const e = document.createElement(tag);
  if (cls) e.className = cls;
  if (text !== undefined && text !== null) e.textContent = text;
  return e;
};
const medMark = (el, field, id, source = 'med_summary') => {
  el.dataset.source = source;
  el.dataset.field = field;
  el.dataset.where = `id=${encodeURIComponent(id)}`;
  return el;
};
const medLink = (cls, text, href) => {
  const a = medEl('a', cls, text);
  a.href = href;
  a.target = '_blank';
  a.rel = 'noopener noreferrer';
  return a;
};
const medIsUrl = (s) => typeof s === 'string' && /^https?:\/\//i.test(s);
// A note as text, with any web address in it made a link that shows the address without "https://www."
const medNote = (text, cls) => {
  const p = medEl('p', `hd-med__note${cls ? ` ${cls}` : ''}`);
  String(text).split(/(https?:\/\/[^\s]+)/i).forEach((part) => {
    if (!medIsUrl(part)) { if (part) p.append(part); return; }
    const url = part.replace(/[.,;:)]+$/, '');
    p.append(medLink('hd-med__link', url.replace(/^https?:\/\/(www\.)?/i, '').replace(/\/$/, ''), url), part.slice(url.length));
  });
  return p;
};
// On Richard's Apple Health medications list: health_name is filled in medicines.csv. Everything else is "also bought".
const medOnList = (m) => typeof m.health_name === 'string' ? m.health_name.trim() !== '' : !!m.health_name;

// ======================= Calculations =======================

dash.calc('med_summary', {
  title: 'Each medicine: orders, what was paid and when the pack runs out',
  description: 'One row per medicine in the list. What an order cost is its own price where known; where Amazon gives only an order total, that total counts when the order held nothing but this medicine, and otherwise the order is counted as shared. Spend includes delivery where the whole order was this medicine. The run-out date assumes the latest pack was started on the day it was delivered and that the daily dose in the list is taken every day.',
  inputs: ['med_list', 'med_orders'],
  fn: (medicines, orders) => {
    const n = (v) => (v === null || v === undefined || v === '' || Number.isNaN(+v) ? null : +v);
    const r2 = (v) => Math.round(v * 100) / 100;
    const key = (o) => `${o.supplier}|${o.order_no || o.date}`;
    const byOrder = d3.group(orders, key);
    const today = Date.parse(`${new Date().toISOString().slice(0, 10)}T00:00:00Z`);
    return medicines.map((m) => {
      const mine = d3.group(orders.filter((o) => o.medicine_id === m.id), key);
      const list = [...mine.values()].map((lines) => {
        const all = byOrder.get(key(lines[0]));
        const items = n(lines[0].items_in_order) || all.length;
        const total = n(lines[0].order_total_gbp);
        const own = lines.every((l) => n(l.price_gbp) !== null) ? d3.sum(lines, (l) => n(l.price_gbp)) : null;
        const whole = all.length === items && all.every((l) => l.medicine_id === m.id)
          ? (total ?? d3.sum(all, (l) => n(l.price_gbp) || 0) + d3.max(all, (l) => n(l.delivery_gbp) || 0) - d3.max(all, (l) => n(l.discount_gbp) || 0))
          : null;
        const units = lines.every((l) => n(l.pack_size) || n(m.pack_size)) ? d3.sum(lines, (l) => (n(l.pack_size) || n(m.pack_size)) * (n(l.qty) || 1)) : null;
        return { date: lines[0].date, no: lines[0].order_no, supplier: lines[0].supplier, delivered: lines[0].delivered, own, whole, total, items, units };
      }).sort((a, b) => d3.ascending(a.date, b.date) || d3.ascending(a.no, b.no));
      const last = list.length ? list[list.length - 1] : null;
      const paid = last ? (last.own ?? last.whole) : null;
      const perDay = n(m.per_day) > 0 ? n(m.per_day) : null;
      const start = last ? last.delivered || last.date : null;
      const end = start && last.units && perDay ? Date.parse(`${start}T00:00:00Z`) + Math.floor(last.units / perDay) * 864e5 : null;
      return {
        id: m.id,
        orders: list.length,
        spent_gbp: r2(d3.sum(list, (o) => o.whole ?? o.own ?? 0)),
        shared_orders: list.filter((o) => o.whole === null && o.own === null).length,
        last_date: last ? last.date : null,
        last_supplier: last ? last.supplier : null,
        last_price_gbp: paid === null ? null : r2(paid),
        last_units: last ? last.units : null,
        unit_price_gbp: paid !== null && last.units ? r2(paid / last.units) : null,
        last_order_total_gbp: last ? last.total : null,
        last_order_items: last ? last.items : null,
        runs_out: end ? new Date(end).toISOString().slice(0, 10) : null,
        days_left: end ? Math.round((end - today) / 864e5) : null,
      };
    });
  },
});

dash.calc('med_totals', {
  title: 'Medicines: how many, orders and spend',
  description: 'Only medicines on the Apple Health medications list (health_name filled in). How many are still taken, orders placed for them and money spent. An order that held only those medicines counts in full, with delivery and less any discount. An order that also held other things counts only the item prices that are known; Amazon\'s export gives just the order total, so those orders are counted as shared.',
  inputs: ['med_list', 'med_orders'],
  fn: (allMedicines, allOrders) => {
    const onList = (m) => (typeof m.health_name === 'string' ? m.health_name.trim() !== '' : !!m.health_name);
    const medicines = allMedicines.filter(onList);
    const ids = new Set(medicines.map((m) => m.id));
    const orders = allOrders.filter((o) => ids.has(o.medicine_id));
    const n = (v) => (v === null || v === undefined || v === '' || Number.isNaN(+v) ? null : +v);
    const byOrder = d3.group(orders, (o) => `${o.supplier}|${o.order_no || o.date}`);
    let spent = 0, shared = 0;
    for (const lines of byOrder.values()) {
      const items = n(lines[0].items_in_order) || lines.length;
      if (lines.length === items) {
        spent += n(lines[0].order_total_gbp) ?? (d3.sum(lines, (l) => n(l.price_gbp) || 0) + d3.max(lines, (l) => n(l.delivery_gbp) || 0) - d3.max(lines, (l) => n(l.discount_gbp) || 0));
      } else {
        spent += d3.sum(lines, (l) => n(l.price_gbp) || 0);
        if (lines.some((l) => n(l.price_gbp) === null)) shared += 1;
      }
    }
    const first = d3.min(orders, (o) => o.date);
    return [{
      medicines: medicines.filter((m) => m.active !== 'no').length,
      orders: byOrder.size,
      spent_gbp: Math.round(spent * 100) / 100,
      shared_orders: shared,
      first_date: first || null,
      first_label: first ? d3.utcFormat('%B %Y')(new Date(`${first}T00:00:00Z`)) : null,
    }];
  },
});

// ======================= Cards: one per medicine, in groups =======================

const medCard = (m, s, ph) => {
  const li = medEl('li', `hd-med${m.active === 'no' ? ' is-inactive' : ''}`);
  li.id = `med-${m.id}`;

  const pic = medEl('div', 'hd-med__pic');
  if (ph && ph.data) {
    const img = new Image();
    img.alt = m.name || m.id;
    img.decoding = 'async';
    img.src = `data:${ph.mime || 'image/webp'};base64,${ph.data}`;
    pic.append(img);
  } else {
    pic.classList.add('is-empty');
    pic.setAttribute('aria-hidden', 'true');
    pic.textContent = (m.name || m.id).replace(/[^A-Za-z]/g, '').slice(0, 2).toUpperCase();
  }

  const head = medEl('div', 'hd-med__head');
  head.append(medEl('h4', 'hd-med__name', m.name || m.id));
  const meta = [m.brand, m.strength, m.form ? m.form.toLowerCase() : null, medN(m.pack_size) ? `${m.pack_size} a pack` : null].filter(Boolean).join(', ');
  if (meta) head.append(medEl('p', 'hd-med__meta', meta));
  const tags = medEl('p', 'hd-med__tags');
  (m.when || '').split(/\s*(?:,|\band\b|&|\+)\s*/i).filter(Boolean).forEach((w) => tags.append(medEl('span', 'hd-med__tag', w[0].toUpperCase() + w.slice(1))));
  if (medN(m.per_day)) tags.append(medEl('span', 'hd-med__tag', `${m.per_day} a day`));
  if (m.active === 'no') tags.append(medEl('span', 'hd-med__tag', 'Stopped'));
  if (tags.childNodes.length) head.append(tags);
  li.append(pic, head);

  const facts = medEl('dl', 'hd-med__facts');
  const fact = (label, build) => {
    const box = medEl('div');
    const dd = medEl('dd');
    build(dd);
    box.append(medEl('dt', null, label), dd);
    facts.append(box);
  };
  const money = (field, source = 'med_summary') => {
    const wrap = medEl('span');
    wrap.append('£', medMark(medEl('span', null, medMoney(source === 'med_list' ? m[field] : s[field])), field, m.id, source));
    return wrap;
  };
  // prescriptions aren't bought online, so their cards leave out the order facts (29 Nov 2026)
  const bought = m.category !== 'Prescription';
  if (bought) fact('Last ordered', (dd) => {
    dd.append(medMark(medEl('span', null, medDay(s.last_date)), 'last_date', m.id));
    if (s.last_supplier) dd.append(medEl('span', 'hd-med__sub', `from ${s.last_supplier}`));
  });
  if (bought) fact('Last paid', (dd) => {
    if (medN(s.last_price_gbp) !== null) {
      dd.append(money('last_price_gbp'));
      if (medN(s.unit_price_gbp) !== null) {
        const sub = medEl('span', 'hd-med__sub');
        sub.append(money('unit_price_gbp'), ' each');
        dd.append(sub);
      }
    } else {
      dd.textContent = '—';
      if (medN(s.last_order_total_gbp) !== null) {
        const sub = medEl('span', 'hd-med__sub');
        sub.append('part of a ', money('last_order_total_gbp'), ' order of ', medMark(medEl('span', null, String(s.last_order_items)), 'last_order_items', m.id), ' items');
        dd.append(sub);
      }
    }
  });
  if (bought) fact('Orders', (dd) => {
    dd.append(medMark(medEl('span', null, String(s.orders || 0)), 'orders', m.id));
    const sub = medEl('span', 'hd-med__sub');
    if (s.orders && !s.shared_orders) sub.append(money('spent_gbp'), ' in all');
    else if (s.orders && medN(s.spent_gbp)) sub.append(money('spent_gbp'), ' plus ', medMark(medEl('span', null, String(s.shared_orders)), 'shared_orders', m.id), ' shared');
    else if (s.orders) sub.textContent = 'bought with other things';
    if (sub.childNodes.length) dd.append(sub);
  });
  if (medN(m.price_now_gbp) !== null) {
    fact('Price now', (dd) => {
      dd.append(money('price_now_gbp', 'med_list'));
      dd.append(medEl('span', 'hd-med__sub', `${m.supplier ? `on ${m.supplier}, ` : ''}${medDay(m.price_checked)}`));
    });
  }
  if (medN(m.per_day)) {
    fact('Pack runs out', (dd) => {
      if (!s.runs_out) {
        dd.textContent = '—';
        dd.append(medEl('span', 'hd-med__sub', 'Needs a pack size'));
        return;
      }
      const soon = s.days_left !== null && s.days_left <= MED_SOON_DAYS;
      dd.append(medMark(medEl('span', soon ? 'is-soon' : null, medDay(s.runs_out)), 'runs_out', m.id));
      const sub = medEl('span', 'hd-med__sub');
      if (s.days_left < 0) sub.textContent = 'already passed, if taken as listed';
      else sub.append('in ', medMark(medEl('span', null, String(s.days_left)), 'days_left', m.id), s.days_left === 1 ? ' day' : ' days');
      dd.append(sub);
    });
  }
  if (facts.childNodes.length) li.append(facts);

  const foot = medEl('div', 'hd-med__foot');
  if (medIsUrl(m.link)) foot.append(medLink('hd-med__buy', m.category === 'Prescription'
    ? `Order${m.supplier ? ` from ${m.supplier}` : ''}`
    : `View product${m.supplier ? ` on ${m.supplier}` : ''}`, m.link)); // was "Buy again" (19 Dec 2026)
  // on a prescription card the note is the card's main text, so it is set larger
  if (m.notes) foot.append(medNote(m.notes, bought ? null : 'is-about'));
  if (foot.childNodes.length) li.append(foot);
  return li;
};

dash.draw('med-cards', (ul) => {
  const st = HD.status('med_list', 'med_summary', 'med_photos');
  ul.classList.toggle('dash-skeleton', st === 'loading');
  if (st !== 'ok') {
    ul.replaceChildren();
    if (st === 'error') ul.append(medEl('li', 'hd-med__msg', 'Failed to load the medicines list.'));
    return;
  }
  const sum = new Map(medRowsOf('med_summary').map((r) => [r.id, r]));
  const pics = new Map(medRowsOf('med_photos').map((r) => [r.id, r]));
  const meds = medRowsOf('med_list').filter(medOnList);
  if (!meds.length) { ul.replaceChildren(medEl('li', 'hd-med__msg', 'No medicines in the list yet.')); return; }
  const rank = (g) => (MED_GROUPS.indexOf(g) + 1 || MED_GROUPS.length + 1);
  const groups = d3.groups(meds, (m) => m.category || 'Other').sort((a, b) => rank(a[0]) - rank(b[0]) || d3.ascending(a[0], b[0]));
  const out = [];
  groups.forEach(([name, list]) => {
    const h = medEl('li', 'hd-meds__group');
    h.append(medEl('h3', null, name));
    out.push(h);
    list.slice()
      .sort((a, b) => d3.ascending(a.active === 'no', b.active === 'no') || d3.descending((sum.get(a.id) || {}).last_date || '', (sum.get(b.id) || {}).last_date || ''))
      .forEach((m) => out.push(medCard(m, sum.get(m.id) || {}, pics.get(m.id))));
  });
  ul.replaceChildren(...out);
});

// ======================= Also bought: not on the Apple Health list, kept for reference =======================

dash.draw('med-also', (ul) => {
  const st = HD.status('med_list');
  if (st !== 'ok') { ul.replaceChildren(); return; }
  const rank = (g) => (MED_GROUPS.indexOf(g) + 1 || MED_GROUPS.length + 1);
  const rows = medRowsOf('med_list').filter((m) => !medOnList(m))
    .sort((a, b) => rank(a.category) - rank(b.category) || d3.ascending(a.name || a.id, b.name || b.id));
  const card = ul.closest('figure');
  if (card) card.hidden = !rows.length;
  ul.replaceChildren(...rows.map((m) => {
    const li = medEl('li');
    li.dataset.key = m.id;
    const name = medIsUrl(m.link) ? medLink('hd-prod hd-li-t', m.name || m.id, m.link) : medEl('span', 'hd-li-t', m.name || m.id);
    const meta = [m.category, m.supplier ? `on ${m.supplier}` : null].filter(Boolean).join(', ');
    li.append(name);
    if (meta) li.append(medEl('span', 'hd-li-d', meta));
    return li;
  }));
});

// ======================= Orders table =======================

dash.draw('med-orders-rows', (tbody) => {
  if (HD.status('med_orders', 'med_list') !== 'ok') { tbody.replaceChildren(); return; }
  const names = new Map(medRowsOf('med_list').filter(medOnList).map((m) => [m.id, m.name]));
  const rows = medRowsOf('med_orders').filter((o) => names.has(o.medicine_id)).sort((a, b) => d3.descending(a.date, b.date) || d3.ascending(a.order_no, b.order_no) || d3.ascending(+a.line, +b.line));
  if (!rows.length) {
    const tr = medEl('tr');
    const td = medEl('td', 'hd-note', 'No orders yet.');
    td.colSpan = 7;
    tr.append(td);
    tbody.replaceChildren(tr);
    return;
  }
  tbody.replaceChildren(...rows.map((o) => {
    const tr = medEl('tr');
    tr.dataset.key = `${encodeURIComponent(o.order_no ?? '')},${encodeURIComponent(o.line ?? '1')}`;
    const prod = medEl('td', 'hd-td-test');
    if (medIsUrl(o.link)) prod.append(medLink('hd-prod', o.product || o.medicine_id, o.link));
    else prod.textContent = o.product || o.medicine_id;
    const items = medN(o.items_in_order) || 1;
    // no order number: the export replaces them with labels (o1, o2 ...) that mean nothing to a reader
    prod.append(medEl('span', 'hd-td-date', [names.get(o.medicine_id), items > 1 ? `${items} items in the order` : null].filter(Boolean).join(', ')));
    tr.append(
      medEl('td', 'hd-nowrap', medDay(o.date)),
      prod,
      medEl('td', null, o.supplier || '—'),
      medEl('td', 'hd-num', String(o.qty ?? 1)),
      medEl('td', 'hd-num', medMoney(o.price_gbp)),
      medEl('td', 'hd-num', medMoney(o.order_total_gbp)),
      medEl('td', 'hd-nowrap', o.delivered ? medDay(o.delivered) : '—'),
    );
    return tr;
  }));
});
