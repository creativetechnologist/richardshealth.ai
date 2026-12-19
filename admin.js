/* The site admin (5 Dec 2026): draws /admin, /admin/comments, /admin/users, /admin/errors, /admin/visitors, /admin/newsletter, /admin/redirects, /admin/log and /admin/audit from the site app's
   /api/admin/* answers (site-app/app/admin.py). The site app answers only the admin's own Google sign-in, so this
   page holds nothing until then. Everything people wrote is added as text, never as HTML. */
(() => {
  'use strict';

  const main = document.getElementById('ad-main');
  const nav = document.getElementById('ad-nav');
  const who = document.getElementById('ad-who');
  const status = document.getElementById('ad-status');
  let me = null;   // the admin, from /api/admin/me
  let drawn = 0;   // which draw is current, so a slow answer for an old page is ignored
  let notice = ''; // shown once on the next page drawn

  // ---- small helpers ------------------------------------------------------------------------------------------------

  const h = (tag, attrs, ...kids) => {
    const el = document.createElement(tag);
    for (const [k, v] of Object.entries(attrs || {})) {
      if (v === null || v === undefined || v === false) continue;
      if (k === 'class') el.className = v;
      else if (k.startsWith('on')) el.addEventListener(k.slice(2), v);
      else el.setAttribute(k, v === true ? '' : v);
    }
    for (const kid of kids.flat(Infinity)) {
      if (kid === null || kid === undefined || kid === false) continue;
      el.append(kid instanceof Node ? kid : document.createTextNode(String(kid)));
    }
    return el;
  };

  // replaceChildren() would show null as the word "null", so lists of parts are flattened and emptied of gaps first
  const nodes = (...parts) => parts.flat(Infinity).filter((x) => x !== null && x !== undefined && x !== false);
  const link = (href, ...kids) => h('a', { href, 'data-admin-link': true }, ...kids);
  const btn = (label, onclick, kind) => h('button', { type: 'button', class: `ad-btn${kind ? ` ad-btn--${kind}` : ''}`, onclick }, label);
  const tag = (text, kind) => h('span', { class: `ad-tag${kind ? ` ad-tag--${kind}` : ''}` }, text);
  const plural = (n, one, many) => `${n} ${n === 1 ? one : (many || `${one}s`)}`;

  const when = (iso) => iso ? new Date(iso).toLocaleString('en-GB', {
    day: 'numeric', month: 'short', year: 'numeric', hour: '2-digit', minute: '2-digit' }) : '';
  const time = (iso) => iso ? h('time', { datetime: iso }, when(iso)) : null;

  const tell = (text) => { status.textContent = ''; setTimeout(() => { status.textContent = text; }, 50); };

  class Problem extends Error {
    constructor(code, message) { super(message); this.code = code; }
  }

  const api = async (method, path, body) => {
    const opts = { method, credentials: 'same-origin', headers: { Accept: 'application/json' } };
    if (method !== 'GET') opts.headers['X-Requested-With'] = 'richardshealth';
    if (body !== undefined) {
      opts.headers['Content-Type'] = 'application/json';
      opts.body = JSON.stringify(body);
    }
    let r;
    try {
      r = await fetch(`/api${path}`, opts);
    } catch (err) {
      throw new Problem(0, 'The admin can’t reach the site app just now. Please try again.');
    }
    let data = null;
    try { data = await r.json(); } catch (err) { /* not JSON */ }
    if (!r.ok) throw new Problem(r.status, (data && data.error) || `Something went wrong (${r.status}). Please try again.`);
    return data;
  };

  const query = (params) => {
    const q = new URLSearchParams();
    for (const [k, v] of Object.entries(params)) if (v !== null && v !== undefined && v !== '') q.set(k, v);
    const s = q.toString();
    return s ? `?${s}` : '';
  };

  // ---- where we are -------------------------------------------------------------------------------------------------

  const where = () => {
    const path = location.pathname.replace(/\/+$/, '') || '/admin';
    const params = Object.fromEntries(new URLSearchParams(location.search));
    const section = { '/admin': 'overview', '/admin/comments': 'comments', '/admin/users': 'users',
      '/admin/errors': 'errors', '/admin/visitors': 'visitors', '/admin/newsletter': 'newsletter', '/admin/redirects': 'redirects',
      '/admin/log': 'log', '/admin/audit': 'audit' }[path] || 'missing';
    return { section, params };
  };

  const go = (url) => {
    history.pushState(null, '', url);
    draw({ moved: true });
  };

  document.addEventListener('click', (e) => {
    const a = e.target.closest('a[data-admin-link]');
    if (!a || e.defaultPrevented || e.button !== 0 || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey) return;
    const url = new URL(a.href, location.href);
    if (url.origin !== location.origin || !url.pathname.startsWith('/admin')) return;
    e.preventDefault();
    go(url.pathname + url.search);
  });
  window.addEventListener('popstate', () => draw({ moved: true }));

  // ---- the frame ----------------------------------------------------------------------------------------------------

  const showWho = () => {
    who.replaceChildren();
    if (!me) return;
    who.append(
      h('span', {}, 'Signed in as ', h('b', {}, me.display_name || me.email)),
      h('span', { class: 'ad-muted' }, `until ${new Date(me.expires_at).toLocaleTimeString('en-GB', { hour: '2-digit', minute: '2-digit' })}`),
      btn('Sign out', async () => {
        try { await api('POST', '/auth/sign-out'); } catch (err) { /* signed out either way */ }
        me = null;
        notice = 'You’re signed out.';
        draw({ moved: true });
      }));
  };

  const showNav = (section) => {
    nav.hidden = !me;
    for (const el of nav.querySelectorAll('[data-nav-count]')) {
      const n = me && me.counts ? me.counts[el.dataset.navCount] : 0;
      el.textContent = n ? ` (${n})` : '';
    }
    for (const a of nav.querySelectorAll('[data-section]')) {
      if (a.dataset.section === section) a.setAttribute('aria-current', 'page');
      else a.removeAttribute('aria-current');
    }
  };

  const render = (view, moved) => {
    const title = h('h1', { tabindex: '-1' }, view.title);
    const parts = [title];
    if (notice) {
      parts.push(h('p', { class: 'ad-flash', role: 'status' }, notice));
      notice = '';
    }
    main.replaceChildren(...nodes(parts, view.body));
    document.title = `${view.title} · Admin · Richard’s Health`;
    if (moved) {
      window.scrollTo(0, 0);
      title.focus({ preventScroll: true });
    }
  };

  const signInView = () => {
    me = null;
    showWho();
    showNav(null);
    const next = location.pathname + location.search;
    return {
      title: 'Sign in to the admin',
      body: [
        h('p', {}, 'Only Richard’s Google account can use the admin, and only for 12 hours at a time. Signing in with an email link doesn’t open it.'),
        h('p', {}, h('a', { class: 'ad-btn ad-btn--go', href: `/api/auth/google/start${query({ next })}` }, 'Sign in with Google')),
        h('p', {}, h('a', { href: '/' }, 'Back to the site')),
      ],
    };
  };

  const problemView = (err) => {
    if (!(err instanceof Problem)) console.error(err); // eslint-disable-line no-console
    return { title: 'Something went wrong', body: [h('p', { class: 'ad-error', role: 'alert' }, err instanceof Problem ? err.message : 'Something went wrong. Please try again.')] };
  };

  const draw = async ({ moved } = {}) => {
    const n = ++drawn;
    const { section, params } = where();
    let view;
    try {
      if (!me || section === 'overview') me = await api('GET', '/admin/me');
      view = await (VIEWS[section] || VIEWS.missing)(params);
    } catch (err) {
      if (n !== drawn) return;
      if (err instanceof Problem && err.code === 401) {
        if (me) notice = 'Your admin session has ended. Please sign in again.';
        view = signInView();
      } else {
        view = problemView(err);
      }
    }
    if (n !== drawn) return;
    showWho();
    showNav(me ? section : null);
    render(view, moved);
  };

  // refreshes the numbers on the Comments tabs after a change
  const recount = async () => {
    try {
      me = await api('GET', '/admin/me');
    } catch (err) {
      return;
    }
    for (const el of document.querySelectorAll('[data-count], [data-nav-count]')) {
      const n = me.counts[el.dataset.count || el.dataset.navCount];
      el.textContent = n ? ` (${n})` : '';
    }
  };

  // ---- asking before a change ---------------------------------------------------------------------------------------

  // Opens a small form in a card's slot: optional words to edit, a reason for the log, an optional tick box.
  const ask = (card, opts) => {
    const slot = card.querySelector('.ad-slot');
    const id = `ad-f${Math.random().toString(36).slice(2, 8)}`;
    const words = opts.text !== undefined
      ? h(opts.multiline ? 'textarea' : 'input', { id: `${id}-t`, class: 'ad-input', rows: opts.multiline ? 8 : null, required: true, maxlength: opts.max || null })
      : null;
    if (words) words.value = opts.text;
    const reason = h('input', { id: `${id}-r`, class: 'ad-input', maxlength: 500, autocomplete: 'off' });
    const tick = opts.tick ? h('input', { id: `${id}-c`, type: 'checkbox', required: true }) : null;
    const error = h('p', { class: 'ad-error', role: 'alert', hidden: true });
    const submit = h('button', { type: 'submit', class: `ad-btn ad-btn--${opts.danger ? 'danger' : 'go'}` }, opts.label);
    const form = h('form', { class: 'ad-ask', onsubmit: async (e) => {
      e.preventDefault();
      submit.disabled = true;
      error.hidden = true;
      try {
        await opts.run({ text: words ? words.value : undefined, reason: reason.value.trim() || null, confirm: tick ? tick.checked : false, form });
        slot.replaceChildren();
      } catch (err) {
        error.textContent = err instanceof Problem ? err.message : 'Something went wrong. Please try again.';
        error.hidden = false;
        submit.disabled = false;
      }
    } },
    opts.warn ? h('p', { class: opts.danger ? 'ad-warn ad-warn--danger' : 'ad-warn' }, opts.warn) : null,
    words ? h('div', { class: 'ad-field' }, h('label', { for: words.id }, opts.textLabel), words) : null,
    h('div', { class: 'ad-field' }, h('label', { for: reason.id }, 'Reason, for the admin log (optional)'), reason),
    tick ? h('div', { class: 'ad-check' }, tick, h('label', { for: tick.id }, opts.tick)) : null,
    opts.extra ? opts.extra(id) : null,
    error,
    h('div', { class: 'ad-row' }, submit, btn('Cancel', () => slot.replaceChildren())));
    slot.replaceChildren(form);
    (words || reason).focus();
  };

  // a message beside the change, and for screen readers
  const noteIn = (card, text) => {
    const done = card.querySelector('.ad-done');
    if (done) done.textContent = text;
    tell(text);
  };

  // ---- Overview -----------------------------------------------------------------------------------------------------

  const overview = async () => {
    const c = me.counts;
    const tile = (n, label, href, urgent) => h('li', { class: `ad-tile${urgent && n ? ' is-urgent' : ''}` },
      link(href, h('span', { class: 'ad-tile__n' }, n), h('span', { class: 'ad-tile__label' }, label)));
    return {
      title: 'Overview',
      body: [
        h('h2', {}, 'Forum'),
        h('ul', { class: 'ad-tiles' },
          tile(c.held, 'Waiting for approval', '/admin/comments?show=held', true),
          tile(c.reported, 'Reported', '/admin/comments?show=reported', true),
          tile(c.posts_today, 'Posts in the last day', '/admin/comments?show=recent'),
          tile(c.hidden, 'Hidden', '/admin/comments?show=hidden')),
        h('h2', {}, 'Users'),
        h('ul', { class: 'ad-tiles' },
          tile(c.users, 'Accounts', '/admin/users'),
          tile(c.banned, 'Banned', '/admin/users?show=banned')),
        h('h2', {}, 'Visitors'),
        h('ul', { class: 'ad-tiles' },
          tile(c.visits_today, 'Visits in the last day', '/admin/visitors')),
        h('h2', {}, 'Newsletter'),
        h('ul', { class: 'ad-tiles' },
          tile(c.subscribers, 'On the list', '/admin/newsletter'),
          tile(c.subscribers_week, 'Joined in the last week', '/admin/newsletter')),
        h('h2', {}, 'Errors'),
        h('ul', { class: 'ad-tiles' },
          tile(c.errors, 'Open errors', '/admin/errors', true)),
        h('p', { class: 'ad-muted' }, `Your admin session ends at ${when(me.expires_at)}. Then sign in with Google again.`),
      ],
    };
  };

  // ---- Comments -----------------------------------------------------------------------------------------------------

  const TABS = [['held', 'Waiting for approval'], ['reported', 'Reported'], ['recent', 'Recent'], ['hidden', 'Hidden']];
  const EMPTY = { held: 'Nothing is waiting for approval.', reported: 'No open reports.', recent: 'No posts yet.',
    hidden: 'Nothing is hidden.' };

  const cards = new Map(); // post id -> { card, post }

  const fillPost = (card, p) => {
    cards.set(p.id, { card, post: p });
    const topicHidden = p.topic.status === 'hidden';
    const live = p.status === 'live' && p.topic.status === 'live' && !p.deleted;
    const tags = [
      p.first ? tag('Opening post') : null,
      p.held ? tag('Waiting for approval', 'held') : null,
      p.status === 'hidden' ? tag('Hidden', 'hidden') : null,
      topicHidden && p.status !== 'hidden' ? tag('Topic hidden', 'hidden') : null,
      p.deleted ? tag('Deleted by its author') : null,
      p.first && p.topic.pinned ? tag('Pinned') : null,
      p.first && p.topic.locked ? tag('Locked') : null,
      p.author.banned ? tag('Author banned', 'hidden') : null,
      p.reports.length ? tag(plural(p.reports.length, 'report'), 'held') : null,
    ];
    const head = h('div', { class: 'ad-card__head' },
      h('p', { class: 'ad-card__where' },
        link(`/admin/users?user=${p.author.id}`, h('b', {}, p.author.display_name || 'No name yet')),
        ' in ', p.board.name, ': ',
        link(`/admin/comments?topic=${p.topic.id}`, p.topic.title)),
      h('p', { class: 'ad-muted' }, time(p.created_at), p.edited_at ? ' · edited' : '', p.likes ? ` · ${plural(p.likes, 'like')}` : '',
        live ? [' · ', h('a', { href: p.url, target: '_blank', rel: 'noopener' }, 'See it on the site')] : null),
      h('p', { class: 'ad-tags' }, tags));
    const warn = !p.held ? null
      : p.matches_list === true ? h('p', { class: 'ad-warn' }, 'These words match the publishing exclusion list. Approve only if the post isn’t about the medicines on that list. Otherwise edit the words first, or reject it.')
        : p.matches_list === null ? h('p', { class: 'ad-warn' }, 'The publishing exclusion list isn’t set, so these words can’t be checked. Set PUBLISH_EXCLUSIONS before approving anything.')
          : h('p', { class: 'ad-muted' }, 'The words no longer match the publishing exclusion list.');
    const body = p.deleted ? h('p', { class: 'ad-card__body ad-muted' }, '(deleted by its author)') : h('p', { class: 'ad-card__body' }, p.body);
    const reports = p.reports.length ? h('div', { class: 'ad-reports' },
      h('h3', {}, 'Reports'),
      h('ul', {}, p.reports.map((r) => h('li', {}, h('span', {}, r.reason), ' ',
        h('span', { class: 'ad-muted' }, `(${r.signed_in ? (r.reporter || 'an account with no name') : 'not signed in'}, ${when(r.created_at)})`))))) : null;
    card.replaceChildren(...nodes(head, warn, body, reports,
      h('div', { class: 'ad-row ad-actions' }, postActions(card, p)),
      h('div', { class: 'ad-slot' }),
      h('p', { class: 'ad-done', role: 'status' })));
  };

  const afterPost = (card) => (r) => {
    fillPost(card, r.post);
    noteIn(card, r.message);
    recount();
  };

  // a change to a topic redraws every card from it, fresh from the site app (whether the words still match, say)
  const afterTopic = (card) => async (r) => {
    const mine = [...cards.values()].filter(({ post }) => post.topic.id === r.topic.id);
    await Promise.all(mine.map(async ({ card: c, post }) => {
      try {
        const fresh = await api('GET', `/admin/posts${query({ post: post.id })}`);
        if (fresh.posts[0]) fillPost(c, fresh.posts[0]);
      } catch (err) { /* left as it was */ }
    }));
    noteIn(card, r.message);
    recount();
  };

  const gone = (card, message) => {
    card.className = 'ad-card ad-card--gone';
    card.replaceChildren(h('p', { role: 'status' }, message));
    tell(message);
    recount();
  };

  const postActions = (card, p) => {
    const url = `/admin/posts/${p.id}`;
    const now = (action) => async () => {
      try { afterPost(card)(await api('POST', `${url}/${action}`, {})); } catch (err) { noteIn(card, err.message); }
    };
    const topicNow = (action) => async () => {
      try { await afterTopic(card)(await api('POST', `/admin/topics/${p.topic.id}/${action}`, {})); } catch (err) { noteIn(card, err.message); }
    };
    const out = [];
    if (p.held) {
      out.push(btn('Approve', p.matches_list === false ? now('approve') : () => ask(card, {
        label: 'Approve', warn: 'Everyone will be able to see it.',
        tick: p.matches_list ? 'I’ve read it: it isn’t about the medicines on the publishing exclusion list.' : null,
        run: async (f) => afterPost(card)(await api('POST', `${url}/approve`, { reason: f.reason, confirm: f.confirm })),
      }), 'go'));
      out.push(btn('Reject', () => ask(card, {
        label: 'Reject', warn: 'It stays hidden, and its author can no longer see it either.',
        run: async (f) => afterPost(card)(await api('POST', `${url}/reject`, { reason: f.reason })),
      })));
    } else if (p.status === 'hidden' || (p.first && p.topic.status === 'hidden')) {
      out.push(btn('Restore', now('restore')));
    } else {
      out.push(btn('Hide', () => ask(card, {
        label: 'Hide', warn: p.first ? 'Nobody else will see it. It’s the opening post, so its topic will be hidden too.' : 'Nobody else will see it.',
        run: async (f) => afterPost(card)(await api('POST', `${url}/hide`, { reason: f.reason })),
      })));
    }
    if (!p.deleted) {
      out.push(btn('Edit', () => ask(card, {
        label: 'Save', text: p.body, textLabel: 'The words', multiline: true, max: 10000,
        warn: p.held ? 'It stays waiting for approval until you approve it.' : 'The new words are checked against the publishing exclusion list; if they match, the post is held.',
        run: async (f) => afterPost(card)(await api('PATCH', url, { body: f.text, reason: f.reason })),
      })));
    }
    if (p.reports.length) out.push(btn('Dismiss reports', now('dismiss-reports')));
    if (!p.first) {
      out.push(btn('Delete', () => ask(card, {
        label: 'Delete for good', danger: true, warn: 'This can’t be undone. Hiding it can be.',
        run: async (f) => { const r = await api('DELETE', url, { reason: f.reason }); gone(card, r.message); },
      }), 'danger'));
    } else {
      out.push(h('span', { class: 'ad-sep', 'aria-hidden': 'true' }));
      out.push(btn(p.topic.pinned ? 'Unpin topic' : 'Pin topic', topicNow(p.topic.pinned ? 'unpin' : 'pin')));
      out.push(btn(p.topic.locked ? 'Unlock topic' : 'Lock topic', topicNow(p.topic.locked ? 'unlock' : 'lock')));
      out.push(btn('Edit title', () => ask(card, {
        label: 'Save', text: p.topic.title, textLabel: 'Title', max: 120,
        warn: 'The topic’s address stays the same.',
        run: async (f) => { await afterTopic(card)(await api('PATCH', `/admin/topics/${p.topic.id}`, { title: f.text, reason: f.reason })); },
      })));
      out.push(btn('Delete topic', () => ask(card, {
        label: 'Delete topic for good', danger: true, warn: 'The topic and every reply in it go for good. This can’t be undone. Hiding it can be.',
        run: async (f) => {
          const r = await api('DELETE', `/admin/topics/${p.topic.id}`, { reason: f.reason });
          for (const { card: c, post } of [...cards.values()]) if (post.topic.id === p.topic.id && c !== card) gone(c, 'Deleted with its topic.');
          gone(card, r.message);
        },
      }), 'danger'));
    }
    return out;
  };

  const pager = (page, more, href) => (page > 1 || more) ? h('nav', { class: 'ad-row ad-pager', 'aria-label': 'Pages' },
    page > 1 ? link(href(page - 1), 'Previous page') : null,
    h('span', { class: 'ad-muted' }, `Page ${page}`),
    more ? link(href(page + 1), 'Next page') : null) : null;

  const comments = async (params) => {
    const page = Number(params.page) || 1;
    const focused = params.post || params.author || params.topic;
    const show = TABS.some(([k]) => k === params.show) ? params.show : 'held';
    const data = await api('GET', `/admin/posts${query({ show, post: params.post, author: params.author, topic: params.topic, page })}`);
    cards.clear();
    const list = h('ul', { class: 'ad-cards' }, data.posts.map((p) => {
      const card = h('li', { class: 'ad-card', id: `post-${p.id}` });
      fillPost(card, p);
      return card;
    }));
    const tabs = focused
      ? h('p', {}, link('/admin/comments', 'All forum posts'))
      : h('nav', { class: 'ad-tabs', 'aria-label': 'Lists' }, h('ul', {}, TABS.map(([k, label]) => {
        const n = data.counts[k];
        return h('li', {}, h('a', { href: `/admin/comments${query({ show: k })}`, 'data-admin-link': true, 'aria-current': k === show ? 'page' : null },
          label, k === 'recent' ? null : h('span', { 'data-count': k }, n ? ` (${n})` : '')));
      })));
    const title = params.post ? 'One post' : params.author ? 'One person’s posts'
      : params.topic ? (data.posts[0] ? data.posts[0].topic.title : 'One topic') : 'Forum';
    return {
      title,
      body: [tabs,
        data.posts.length ? list : h('p', { class: 'ad-muted' }, focused ? 'No posts.' : EMPTY[show]),
        pager(page, data.more, (n) => `/admin/comments${query({ ...params, show: focused ? null : show, page: n })}`)],
    };
  };

  // ---- Users --------------------------------------------------------------------------------------------------------

  const PROVIDER_NAMES = { google: 'Google', microsoft: 'Microsoft', linkedin: 'LinkedIn', facebook: 'Facebook' };
  const fillUser = (card, u) => {
    const ways = ['Email link', ...u.providers.map((p) => PROVIDER_NAMES[p] || p)];
    const actions = [];
    if (u.posts) actions.push(h('a', { class: 'ad-btn', href: `/admin/comments?author=${u.id}`, 'data-admin-link': true }, 'See their posts'));
    actions.push(h('a', { class: 'ad-btn', href: `/admin/audit?person=${u.id}`, 'data-admin-link': true }, 'See their changes'));
    if (u.banned_at) {
      actions.push(btn('Unban', async () => {
        try {
          const r = await api('POST', `/admin/users/${u.id}/unban`, {});
          fillUser(card, r.user);
          noteIn(card, r.message);
        } catch (err) { noteIn(card, err.message); }
      }));
    } else if (!u.is_admin) {
      actions.push(btn('Ban', () => ask(card, {
        label: 'Ban', danger: true, warn: 'They’re signed out at once, and can’t sign in, post, like or report until you unban them.',
        extra: (id) => h('div', { class: 'ad-check' }, h('input', { id: `${id}-h`, type: 'checkbox', class: 'ad-hideposts' }),
          h('label', { for: `${id}-h` }, `Hide their posts as well${u.posts ? ` (${u.posts})` : ''}`)),
        run: async (f) => {
          const r = await api('POST', `/admin/users/${u.id}/ban`, { reason: f.reason, hide_posts: f.form.querySelector('.ad-hideposts').checked });
          fillUser(card, r.user);
          noteIn(card, r.message);
        },
      }), 'danger'));
    }
    card.replaceChildren(...nodes(
      h('div', { class: 'ad-card__head' },
        h('p', { class: 'ad-card__where' }, h('b', {}, u.display_name || 'No name yet'), ' ', h('span', { class: 'ad-muted' }, u.email)),
        h('p', { class: 'ad-tags' }, u.is_admin ? tag('Admin') : null, u.banned_at ? tag('Banned', 'hidden') : null,
          u.reply_emails ? null : tag('Reply emails off'))),
      h('p', { class: 'ad-muted' }, 'Joined ', time(u.created_at), u.last_seen_at ? [' · last signed in ', time(u.last_seen_at)] : null,
        ` · signs in with ${ways.join(' or ')}`),
      h('p', {}, plural(u.posts, 'post'), u.held ? `, ${u.held} waiting for approval` : '', u.hidden ? `, ${u.hidden} hidden` : ''),
      u.banned_at ? h('p', { class: 'ad-warn' }, `Banned ${when(u.banned_at)}.`, u.ban_reason ? ` Reason: ${u.ban_reason}` : '') : null,
      h('div', { class: 'ad-row ad-actions' }, actions),
      h('div', { class: 'ad-slot' }),
      h('p', { class: 'ad-done', role: 'status' })));
  };

  const users = async (params) => {
    const page = Number(params.page) || 1;
    const show = params.show === 'banned' ? 'banned' : 'all';
    const data = await api('GET', `/admin/users${query({ q: params.q, show, user: params.user, page })}`);
    const search = h('input', { id: 'ad-q', class: 'ad-input', type: 'search', name: 'q', maxlength: 100, autocomplete: 'off', placeholder: 'Name or email address' });
    search.value = params.q || '';
    const form = h('form', { class: 'ad-search', role: 'search', onsubmit: (e) => {
      e.preventDefault();
      go(`/admin/users${query({ q: search.value.trim(), show: show === 'banned' ? 'banned' : null })}`);
    } }, h('label', { for: 'ad-q' }, 'Search accounts'), h('div', { class: 'ad-row' }, search, h('button', { type: 'submit', class: 'ad-btn' }, 'Search')));
    const list = h('ul', { class: 'ad-cards' }, data.users.map((u) => {
      const card = h('li', { class: 'ad-card' });
      fillUser(card, u);
      return card;
    }));
    return {
      title: params.user ? 'One account' : 'Users',
      body: [
        params.user ? h('p', {}, link('/admin/users', 'All accounts')) : [form,
          h('nav', { class: 'ad-tabs', 'aria-label': 'Lists' }, h('ul', {},
            h('li', {}, h('a', { href: '/admin/users', 'data-admin-link': true, 'aria-current': show === 'all' ? 'page' : null }, 'Everyone')),
            h('li', {}, h('a', { href: '/admin/users?show=banned', 'data-admin-link': true, 'aria-current': show === 'banned' ? 'page' : null }, 'Banned'))))],
        data.users.length ? list : h('p', { class: 'ad-muted' }, params.q ? 'Nobody matches that.' : show === 'banned' ? 'Nobody is banned.' : 'No accounts yet.'),
        pager(page, data.more, (n) => `/admin/users${query({ ...params, page: n })}`),
      ],
    };
  };

  // ---- Errors -------------------------------------------------------------------------------------------------------

  const KINDS = { browser: 'In a visitor’s browser', server: 'In the site app' };

  // a short name for a browser from its user agent, for the card (the full one is under More detail)
  const browserName = (ua) => {
    if (!ua) return null;
    const name = /Edg\//.test(ua) ? 'Edge' : /Firefox\//.test(ua) ? 'Firefox' : /Chrome\//.test(ua) ? 'Chrome'
      : /Safari\//.test(ua) ? 'Safari' : 'another browser';
    const on = /iPhone|iPad/.test(ua) ? 'iOS' : /Android/.test(ua) ? 'Android' : /Mac OS X/.test(ua) ? 'Mac'
      : /Windows/.test(ua) ? 'Windows' : /Linux/.test(ua) ? 'Linux' : null;
    return on ? `${name} on ${on}` : name;
  };

  const fillError = (card, e) => {
    const action = (label, verb, kind) => btn(label, async () => {
      try {
        const r = await api('POST', `/admin/errors/${e.id}/${verb}`, {});
        fillError(card, r.error);
        noteIn(card, r.message);
        recount();
      } catch (err) { noteIn(card, err.message); }
    }, kind);
    const more = [
      e.stack ? h('pre', { class: 'ad-card__body ad-stack' }, e.stack) : null,
      e.browser ? h('p', { class: 'ad-muted' }, `Latest browser: ${e.browser}`) : null,
    ];
    card.replaceChildren(...nodes(
      h('div', { class: 'ad-card__head' },
        h('p', { class: 'ad-tags' }, tag(KINDS[e.kind] || e.kind), e.resolved_at ? tag('Marked fixed') : tag('Open', 'hidden')),
        h('p', { class: 'ad-card__where' }, h('b', {}, e.message))),
      h('p', { class: 'ad-muted' }, e.location ? [h('code', {}, e.location), ' · '] : null,
        e.page ? ['on ', h('code', {}, e.page), ' · '] : null,
        e.kind === 'browser' && e.browser ? `${browserName(e.browser)} · ` : null,
        plural(e.count, 'time'), ' · first ', time(e.first_seen), ' · last ', time(e.last_seen),
        e.resolved_at ? [' · marked fixed ', time(e.resolved_at)] : null),
      nodes(more).length ? h('details', { class: 'ad-more' }, h('summary', {}, 'More detail'), more) : null,
      h('div', { class: 'ad-row ad-actions' },
        e.resolved_at ? action('Reopen', 'reopen') : action('Mark fixed', 'fixed', 'go'),
        btn('Delete', () => ask(card, {
          label: 'Delete for good', danger: true, warn: 'Its count and history go. If it happens again, it starts a new entry.',
          run: async (f) => { gone(card, (await api('DELETE', `/admin/errors/${e.id}`, { reason: f.reason })).message); },
        }), 'danger')),
      h('div', { class: 'ad-slot' }),
      h('p', { class: 'ad-done', role: 'status' })));
  };

  const siteErrors = async (params) => {
    const page = Number(params.page) || 1;
    const show = params.show === 'fixed' ? 'fixed' : 'open';
    const data = await api('GET', `/admin/errors${query({ show, error: params.error, page })}`);
    const list = h('ul', { class: 'ad-cards' }, data.errors.map((e) => {
      const card = h('li', { class: 'ad-card', id: `error-${e.id}` });
      fillError(card, e);
      return card;
    }));
    return {
      title: params.error ? 'One error' : 'Errors',
      body: [
        params.error ? h('p', {}, link('/admin/errors', 'All errors')) : [
          h('p', { class: 'ad-muted' }, 'Scripts failing in visitors’ browsers, and the site app failing to answer. The same error again adds to its count. A new one, or one marked fixed that happens again, sends you an email.'),
          h('nav', { class: 'ad-tabs', 'aria-label': 'Lists' }, h('ul', {},
            h('li', {}, h('a', { href: '/admin/errors', 'data-admin-link': true, 'aria-current': show === 'open' ? 'page' : null }, 'Open', h('span', { 'data-count': 'errors' }, data.open ? ` (${data.open})` : ''))),
            h('li', {}, h('a', { href: '/admin/errors?show=fixed', 'data-admin-link': true, 'aria-current': show === 'fixed' ? 'page' : null }, 'Marked fixed'))))],
        data.errors.length ? list : h('p', { class: 'ad-muted' }, show === 'fixed' ? 'Nothing is marked fixed.' : 'No open errors.'),
        pager(page, data.more, (n) => `/admin/errors${query({ ...params, page: n })}`),
      ],
    };
  };

  // ---- Visitors -----------------------------------------------------------------------------------------------------

  const PERIODS = [[1, 'the last hour'], [24, 'the last 24 hours'], [168, 'the last 7 days'], [720, 'the last 30 days'], [2160, 'the last 90 days']];
  const TOPS = [5, 10, 20, 50];
  const MEDIUMS = { organic: 'Search', social: 'Social', ai: 'AI assistant', email: 'Email', referral: 'Link on a site',
    cpc: 'Paid ad', campaign: 'Campaign', direct: 'Direct', internal: 'Within the site' };
  const num = (n) => Number(n || 0).toLocaleString('en-GB');
  const sourceName = (s) => s === '(direct)' ? 'Direct (typed, bookmarked or no referrer)' : s === '(internal)' ? 'Within the site' : s;

  const smallTable = (heading, rows, label) => h('section', { class: 'ad-mini' },
    h('h3', {}, heading),
    rows.length ? h('table', { class: 'ad-log' },
      h('thead', {}, h('tr', {}, h('th', { scope: 'col' }, label), h('th', { scope: 'col', class: 'ad-num' }, 'Page views'))),
      h('tbody', {}, rows.map((r) => h('tr', {}, h('td', {}, r.name || h('span', { class: 'ad-muted' }, 'Not known')), h('td', { class: 'ad-num' }, num(r.count))))))
      : h('p', { class: 'ad-muted' }, 'None yet.'));

  const smallTableOf = (heading, rows, label, counted) => h('section', { class: 'ad-mini' },
    h('h3', {}, heading),
    h('table', { class: 'ad-log' },
      h('thead', {}, h('tr', {}, h('th', { scope: 'col' }, label), h('th', { scope: 'col', class: 'ad-num' }, counted))),
      h('tbody', {}, rows.map((r) => h('tr', {}, h('td', {}, r.name || h('span', { class: 'ad-muted' }, 'Not known')), h('td', { class: 'ad-num' }, num(r.count)))))));

  const visitDetail = (v) => {
    const pairs = [
      ['Address', v.query ? `${v.path}?${v.query}` : v.path], ['Title', v.title], ['Came from', v.referrer],
      ['Source', `${sourceName(v.source)} (${MEDIUMS[v.medium] || v.medium})`],
      ...Object.entries(v.utm).map(([k, val]) => [`utm_${k}`, val]),
      ['Ad click id', v.click_id], ['First page in its tab', v.landing ? 'Yes' : 'No'], ['How it opened', v.navigation],
      ['IP address', v.ip], ['Country', v.country], ['Browser', v.user_agent], ['Device', v.device],
      ['Screen', v.screen], ['Window', v.viewport], ['Pixel ratio', v.pixel_ratio], ['Languages', v.language],
      ['Time zone', v.timezone], ['Connection', v.connection], ['Tab', v.session],
      ['Signed in as', v.user_id ? link(`/admin/users${query({ user: v.user_id })}`, v.user || `Account ${v.user_id}`) : null],
    ].filter(([, val]) => val !== null && val !== undefined && val !== '');
    return h('details', { class: 'ad-more' }, h('summary', {}, 'Everything recorded'), fieldList(pairs));
  };

  const visitors = async (params) => {
    const hours = PERIODS.some(([n]) => String(n) === params.hours) ? Number(params.hours) : 24;
    const top = TOPS.includes(Number(params.top)) ? Number(params.top) : 10;
    const bots = params.bots === '1';
    const page = Number(params.page) || 1;
    const data = await api('GET', `/admin/visits${query({ hours, top, bots: bots ? 'true' : null, source: params.source, page })}`);
    const here = (changes) => `/admin/visitors${query({ hours: hours === 24 ? null : hours, top: top === 10 ? null : top, bots: bots ? 1 : null, source: params.source, ...changes })}`;
    const period = PERIODS.find(([n]) => n === hours)[1];

    const field = (id, label, input) => h('div', { class: 'ad-field' }, h('label', { for: id }, label), input);
    const periodIn = h('select', { id: 'ad-vp', class: 'ad-input' }, PERIODS.map(([n, label]) => h('option', { value: n }, `In ${label}`)));
    periodIn.value = String(hours);
    const topIn = h('select', { id: 'ad-vt', class: 'ad-input' }, TOPS.map((n) => h('option', { value: n }, `Top ${n}`)));
    topIn.value = String(top);
    const botsIn = h('input', { id: 'ad-vb', type: 'checkbox' });
    botsIn.checked = bots;
    const form = h('form', { class: 'ad-search ad-visit-filters', onsubmit: (e) => {
      e.preventDefault();
      go(`/admin/visitors${query({ hours: periodIn.value === '24' ? null : periodIn.value, top: topIn.value === '10' ? null : topIn.value, bots: botsIn.checked ? 1 : null, source: params.source })}`);
    } },
    field('ad-vt', 'Sources', topIn), field('ad-vp', 'Period', periodIn),
    h('label', { class: 'ad-check', for: 'ad-vb' }, botsIn, ' Include bots and crawlers'),
    h('button', { type: 'submit', class: 'ad-btn ad-btn--go' }, 'Show'));

    const t = data.totals;
    const stat = (n, label) => h('li', { class: 'ad-tile' }, h('div', {}, h('span', { class: 'ad-tile__n' }, num(n)), h('span', { class: 'ad-tile__label' }, label)));
    const most = Math.max(1, ...data.sources.map((r) => r.visits));
    const sources = h('table', { class: 'ad-log ad-sources' },
      h('thead', {}, h('tr', {}, h('th', { scope: 'col', class: 'ad-num' }, '#'), h('th', { scope: 'col' }, 'Source'), h('th', { scope: 'col' }, 'Kind'),
        h('th', { scope: 'col', class: 'ad-num' }, 'Visits'), h('th', { scope: 'col', class: 'ad-num' }, 'Visitors'),
        h('th', { scope: 'col', class: 'ad-num' }, 'Page views'), h('th', { scope: 'col' }, 'Latest'))),
      h('tbody', {}, data.sources.map((r, i) => h('tr', { 'aria-current': params.source === r.source ? 'true' : null },
        h('td', { class: 'ad-num ad-muted' }, i + 1),
        h('td', {}, link(here({ source: r.source, page: null }), sourceName(r.source)),
          h('span', { class: 'ad-bar', 'aria-hidden': 'true' }, h('span', { style: `width:${(100 * r.visits / most).toFixed(1)}%` }))),
        h('td', {}, MEDIUMS[r.medium] || r.medium),
        h('td', { class: 'ad-num' }, h('b', {}, num(r.visits))), h('td', { class: 'ad-num' }, num(r.visitors)),
        h('td', { class: 'ad-num' }, num(r.pages)), h('td', {}, time(r.last))))));

    // one line per campaign and post (18 Dec 2026), for the Monday report
    const camps = data.campaigns || [];
    const campaigns = camps.length ? h('div', { class: 'ad-scroll' }, h('table', { class: 'ad-log ad-campaigns' },
      h('thead', {}, h('tr', {}, h('th', { scope: 'col' }, 'Campaign'), h('th', { scope: 'col' }, 'Post'),
        h('th', { scope: 'col' }, 'Came through'), h('th', { scope: 'col', class: 'ad-num' }, 'Visits'),
        h('th', { scope: 'col', class: 'ad-num' }, 'Visitors'), h('th', { scope: 'col', class: 'ad-num' }, 'Page views'),
        h('th', { scope: 'col' }, 'Latest'))),
      h('tbody', {}, camps.map((c) => h('tr', {},
        h('td', {}, h('code', {}, c.campaign)), h('td', {}, c.content ? h('code', {}, c.content) : h('span', { class: 'ad-muted' }, 'Not tagged')),
        h('td', {}, c.sources || '', c.mediums ? h('div', { class: 'ad-muted ad-source' }, c.mediums) : null),
        h('td', { class: 'ad-num' }, h('b', {}, num(c.visits))), h('td', { class: 'ad-num' }, num(c.visitors)),
        h('td', { class: 'ad-num' }, num(c.pages)), h('td', {}, time(c.last)))))))
      : h('p', { class: 'ad-muted' }, `No visits from tagged links in ${period}.`);

    const views = h('table', { class: 'ad-log ad-visits' },
      h('thead', {}, h('tr', {}, ['When', 'Page', 'Source', 'Browser', 'Address'].map((x) => h('th', { scope: 'col' }, x)))),
      h('tbody', {}, data.visits.map((v) => h('tr', {},
        h('td', {}, time(v.at)),
        h('td', {}, h('code', {}, v.path), v.landing ? [' ', tag('Arrived')] : null, v.bot ? [' ', tag('Bot', 'hidden')] : null, visitDetail(v)),
        h('td', {}, sourceName(v.source), h('div', { class: 'ad-muted ad-source' }, MEDIUMS[v.medium] || v.medium)),
        h('td', {}, [v.browser, v.os].filter(Boolean).join(' on ') || h('span', { class: 'ad-muted' }, 'Not known'), v.device ? h('div', { class: 'ad-muted ad-source' }, v.device) : null),
        h('td', {}, v.ip ? h('code', {}, v.ip) : h('span', { class: 'ad-muted' }, 'Not known'), v.country ? h('div', { class: 'ad-muted ad-source' }, v.country) : null)))));

    return {
      title: 'Visitors',
      body: [
        h('p', { class: 'ad-muted' }, 'Every page view on the site, sent by visits.js on each page. A visit is someone arriving from somewhere: the first page in a browser tab. Their later pages count as page views from the same source. Visitors are counted by IP address and browser. People who turned analytics off, or whose browser asks not to be tracked, aren’t recorded.'),
        form,
        h('ul', { class: 'ad-tiles' }, stat(t.visits, 'Visits'), stat(t.visitors, 'Visitors'), stat(t.pages, 'Page views'),
          bots ? null : stat(t.bots, 'Bot page views left out')),
        h('h2', {}, `Top ${top} sources of visits in ${period}`),
        data.sources.length ? h('div', { class: 'ad-scroll' }, sources) : h('p', { class: 'ad-muted' }, `No visits in ${period}.`),
        h('h2', { id: 'campaigns' }, `Campaigns and posts in ${period}`),
        h('p', { class: 'ad-muted' }, 'Visits that arrived on a tagged link (utm_campaign), one line per post (utm_content). Page views count the tagged page and the pages after it in the same tab. Make the links with tools/utm.py.'),
        campaigns,
        h('div', { class: 'ad-minis' },
          smallTable('Pages', data.pages, 'Page'), smallTable('Devices', data.devices, 'Device'),
          smallTable('Browsers', data.browsers, 'Browser'), smallTable('Countries', data.countries, 'Country')),
        h('h2', { id: 'views' }, params.source ? `Page views from ${sourceName(params.source)}` : 'Page views, newest first'),
        params.source ? h('p', {}, link(here({ source: null, page: null }), 'Show every source')) : null,
        data.visits.length ? h('div', { class: 'ad-scroll' }, views) : h('p', { class: 'ad-muted' }, 'None.'),
        pager(page, data.more, (n) => here({ page: n })),
      ],
    };
  };

  // ---- Newsletter ---------------------------------------------------------------------------------------------------

  const FREQ_NAMES = { weekly: 'Weekly', monthly: 'Monthly', occasional: 'Occasionally' };
  const FROM = { popup: 'Pop-up', 'sign-up': 'Account sign-up', account: 'Account page', admin: 'Added in the admin' };
  const LISTS = [['subscribed', 'On the list'], ['unsubscribed', 'Unsubscribed'], ['all', 'Everyone']];

  const newsletter = async (params) => {
    const page = Number(params.page) || 1;
    const show = LISTS.some(([k]) => k === params.show) ? params.show : 'subscribed';
    const frequency = FREQ_NAMES[params.frequency] ? params.frequency : '';
    const q = (params.q || '').slice(0, 100);
    const filters = { show: show === 'subscribed' ? null : show, frequency: frequency || null, q: q || null };
    const data = await api('GET', `/admin/newsletter${query({ show, frequency, q, subscriber: params.subscriber, page })}`);
    const st = data.stats;
    const here = (changes) => `/admin/newsletter${query({ ...filters, ...changes })}`;

    const stat = (n, label, href) => h('li', { class: 'ad-tile' }, href
      ? link(href, h('span', { class: 'ad-tile__n' }, num(n)), h('span', { class: 'ad-tile__label' }, label))
      : h('div', {}, h('span', { class: 'ad-tile__n' }, num(n)), h('span', { class: 'ad-tile__label' }, label)));

    // how the list splits by how often people want to hear
    const total = Math.max(1, st.subscribed);
    const split = h('div', { class: 'ad-split' },
      h('div', { class: 'ad-split__bar', 'aria-hidden': 'true' }, Object.keys(FREQ_NAMES).map((f) => st.frequencies[f]
        ? h('span', { class: `ad-split__${f}`, style: `width:${(100 * st.frequencies[f] / total).toFixed(1)}%` }) : null)),
      h('ul', { class: 'ad-split__key' }, Object.entries(FREQ_NAMES).map(([f, name]) => h('li', {},
        h('i', { class: `ad-split__${f}`, 'aria-hidden': 'true' }),
        link(`/admin/newsletter${query({ frequency: f })}`, name), ' ', h('b', {}, num(st.frequencies[f])),
        st.subscribed ? h('span', { class: 'ad-muted' }, ` (${Math.round(100 * st.frequencies[f] / st.subscribed)}%)`) : null))));

    const field = (id, label, input) => h('div', { class: 'ad-field' }, h('label', { for: id }, label), input);
    const showIn = h('select', { id: 'ad-ns', class: 'ad-input' }, LISTS.map(([k, label]) => h('option', { value: k }, label)));
    showIn.value = show;
    const freqIn = h('select', { id: 'ad-nf', class: 'ad-input' }, h('option', { value: '' }, 'Any'),
      Object.entries(FREQ_NAMES).map(([k, label]) => h('option', { value: k }, label)));
    freqIn.value = frequency;
    const qIn = h('input', { id: 'ad-nq', class: 'ad-input', type: 'search', maxlength: 100, autocomplete: 'off', placeholder: 'Part of an address' });
    qIn.value = q;
    const form = h('form', { class: 'ad-search ad-visit-filters', onsubmit: (e) => {
      e.preventDefault();
      go(`/admin/newsletter${query({ show: showIn.value === 'subscribed' ? null : showIn.value, frequency: freqIn.value || null, q: qIn.value.trim() || null })}`);
    } },
    field('ad-nq', 'Search', qIn), field('ad-ns', 'Show', showIn), field('ad-nf', 'How often', freqIn),
    h('button', { type: 'submit', class: 'ad-btn ad-btn--go' }, 'Show'),
    h('a', { class: 'ad-btn', href: `/api/admin/newsletter.csv${query({ show, frequency: frequency || null, q: q || null })}`, download: true }, 'Download as CSV'));

    // adding someone who asked another way
    const addEmail = h('input', { id: 'ad-na', class: 'ad-input', type: 'email', required: true, maxlength: 254, autocomplete: 'off' });
    const addFreq = h('select', { id: 'ad-naf', class: 'ad-input' }, Object.entries(FREQ_NAMES).map(([k, label]) => h('option', { value: k }, label)));
    addFreq.value = 'monthly';
    const addWhy = h('input', { id: 'ad-nar', class: 'ad-input', maxlength: 500, autocomplete: 'off', placeholder: 'For example: asked by email' });
    const addError = h('p', { class: 'ad-error', role: 'alert', hidden: true });
    const add = h('details', { class: 'ad-more ad-add' }, h('summary', {}, 'Add someone who asked to join'),
      h('form', { class: 'ad-ask', onsubmit: async (e) => {
        e.preventDefault();
        addError.hidden = true;
        try {
          const r = await api('POST', '/admin/newsletter', { email: addEmail.value.trim(), frequency: addFreq.value, reason: addWhy.value.trim() || null });
          notice = r.message;
          draw();
        } catch (err) { addError.textContent = err.message; addError.hidden = false; }
      } },
      h('p', { class: 'ad-muted' }, 'Only add people who asked you to. They get the welcome email, with the link to change how often or unsubscribe.'),
      h('div', { class: 'ad-visit-filters' }, field('ad-na', 'Email address', addEmail), field('ad-naf', 'How often', addFreq), field('ad-nar', 'Reason, for the admin log (optional)', addWhy)),
      addError, h('div', { class: 'ad-row' }, h('button', { type: 'submit', class: 'ad-btn ad-btn--go' }, 'Add to the list'))));

    const actions = (s) => {
      const cell = h('td', { class: 'ad-sub-actions' });
      const buttons = h('div', { class: 'ad-row' },
        s.unsubscribed_at ? null : btn('Unsubscribe', () => ask(cell, {
          label: 'Unsubscribe them', warn: `${s.email} stops getting the newsletter. They can sign up again themselves.`,
          run: async ({ reason }) => { const r = await api('POST', `/admin/newsletter/${s.id}/unsubscribe`, { reason }); notice = r.message; draw(); },
        })),
        btn('Delete', () => ask(cell, {
          label: 'Delete for good', danger: true,
          warn: `Removes ${s.email} from the list entirely, as if they had never signed up. Use this when someone asks to be forgotten; otherwise Unsubscribe keeps a record that they left.`,
          run: async ({ reason }) => { const r = await api('DELETE', `/admin/newsletter/${s.id}`, { reason }); notice = r.message; draw(); },
        }), 'danger'));
      cell.append(buttons, h('div', { class: 'ad-slot' }));
      return cell;
    };

    const table = h('table', { class: 'ad-log ad-subs' },
      h('thead', {}, h('tr', {}, ['Email', 'How often', 'Joined', 'From', ''].map((t) => h('th', { scope: 'col' }, t)))),
      h('tbody', {}, data.subscribers.map((s) => h('tr', { class: s.unsubscribed_at ? 'is-gone' : null, 'aria-current': params.subscriber === String(s.id) ? 'true' : null },
        h('td', {}, h('b', {}, s.email),
          s.unsubscribed_at ? h('div', { class: 'ad-muted ad-source' }, 'Unsubscribed ', time(s.unsubscribed_at)) : null,
          s.user_id ? h('div', { class: 'ad-source' }, link(`/admin/users${query({ user: s.user_id })}`, s.user ? `Account: ${s.user}` : 'Has an account')) : null),
        h('td', {}, tag(FREQ_NAMES[s.frequency] || s.frequency)),
        h('td', {}, time(s.subscribed_at), s.created_at !== s.subscribed_at ? h('div', { class: 'ad-muted ad-source' }, 'First joined ', time(s.created_at)) : null),
        h('td', {}, FROM[s.source] || s.source, s.page ? h('div', { class: 'ad-muted ad-source' }, h('code', {}, s.page)) : null),
        actions(s)))));

    const listName = LISTS.find(([k]) => k === show)[1];
    const narrowed = params.subscriber ? 'one subscriber' : [frequency ? FREQ_NAMES[frequency].toLowerCase() : null, q ? `matching “${q}”` : null].filter(Boolean).join(', ');
    return {
      title: 'Newsletter',
      body: [
        h('p', { class: 'ad-muted' }, 'Everyone who signed up for the newsletter: from the pop-up on the site, when making an account (the box is ticked to start with), or on their account page. You get an email for every sign-up and every unsubscribe. Every email to a subscriber should use their own link, from the CSV, to change how often or unsubscribe.'),
        h('ul', { class: 'ad-tiles' },
          stat(st.subscribed, 'On the list', '/admin/newsletter'),
          stat(st.week, 'Joined in the last 7 days'),
          stat(st.month, 'Joined in the last 30 days'),
          stat(st.unsubscribed_month, 'Unsubscribed in the last 30 days', '/admin/newsletter?show=unsubscribed')),
        h('h2', {}, 'How often they want to hear'),
        st.subscribed ? split : h('p', { class: 'ad-muted' }, 'Nobody is on the list yet.'),
        st.sources.length ? h('div', { class: 'ad-minis' },
          smallTableOf('Where they signed up', st.sources.map((r) => ({ name: FROM[r.name] || r.name, count: r.count })), 'From', 'People'),
          st.pages.length ? smallTableOf('Pages the pop-up won them on', st.pages, 'Page', 'People') : null) : null,
        h('h2', {}, `${listName}${narrowed ? `: ${narrowed}` : ''}`),
        form,
        add,
        (params.subscriber || narrowed) ? h('p', {}, link('/admin/newsletter', 'Show everyone on the list')) : null,
        data.subscribers.length ? h('div', { class: 'ad-scroll' }, table) : h('p', { class: 'ad-muted' }, q || frequency ? 'Nobody matches that.' : 'Nobody yet.'),
        pager(page, data.more, (n) => here({ page: n })),
      ],
    };
  };

  // ---- Redirects and short links (19 Dec 2026) ----------------------------------------------------------------------

  const redirectsView = async () => {
    const data = await api('GET', '/admin/redirects');
    const opts = data.options;
    const field = (id, label, input, hint) => h('div', { class: 'ad-field' }, h('label', { for: id }, label), input,
      hint ? h('span', { class: 'ad-muted ad-source' }, hint) : null);
    const input = (id, attrs) => h('input', { id, class: 'ad-input', autocomplete: 'off', ...attrs });
    const choose = (id, choices) => h('select', { id, class: 'ad-input' }, h('option', { value: '' }, 'None'),
      choices.map(([v, label]) => h('option', { value: v }, label)));

    // one form, for adding or changing either kind
    const editor = (kind, r, onCancel) => {
      const p = `ad-r${Math.random().toString(36).slice(2, 7)}`;
      const isShort = kind === 'short';
      const from = input(`${p}-f`, { required: true, maxlength: 300, placeholder: isShort ? 'hba1c' : '/old-page' });
      from.value = r ? (isShort ? r.from_path.slice(4) : r.from_path) : '';
      const to = input(`${p}-t`, { required: true, maxlength: 1000, placeholder: '/hba1c-blood-sugar-diabetes-medicines' });
      to.value = r ? r.to_url : '';
      const perm = h('input', { id: `${p}-p`, type: 'checkbox' });
      perm.checked = r ? r.permanent : !isShort;
      const src = choose(`${p}-s`, opts.sources.map((x) => [x, x]));
      const med = choose(`${p}-m`, Object.entries(opts.mediums).map(([k, v]) => [k, `${k}: ${v}`]));
      const camp = input(`${p}-c`, { maxlength: 100, list: `${p}-cl`, placeholder: 'story-so-far' });
      const content = input(`${p}-n`, { maxlength: 100, placeholder: '2026-12-21-54kg' });
      if (r) {
        src.value = r.utm_source || '';
        med.value = r.utm_medium || '';
        camp.value = r.utm_campaign || '';
        content.value = r.utm_content || '';
      }
      const note = input(`${p}-o`, { maxlength: 300, placeholder: isShort ? 'For example: X post, 21 Dec' : 'For example: the old blood tests page' });
      note.value = r ? r.note || '' : '';
      const why = input(`${p}-r`, { maxlength: 500 });
      const error = h('p', { class: 'ad-error', role: 'alert', hidden: true });
      const submit = h('button', { type: 'submit', class: 'ad-btn ad-btn--go' }, r ? 'Save' : isShort ? 'Add the short link' : 'Add the redirect');
      const form = h('form', { class: 'ad-ask', onsubmit: async (e) => {
        e.preventDefault();
        submit.disabled = true;
        error.hidden = true;
        const body = {
          from_path: isShort ? `/go/${from.value.trim().replace(/^\/?(go\/)?/i, '')}` : from.value.trim(),
          to_url: to.value.trim(), permanent: perm.checked, note: note.value.trim() || null, reason: why.value.trim() || null,
          utm_source: isShort ? src.value || null : null, utm_medium: isShort ? med.value || null : null,
          utm_campaign: isShort ? camp.value.trim() || null : null, utm_content: isShort ? content.value.trim() || null : null,
        };
        try {
          const res = await api(r ? 'PATCH' : 'POST', r ? `/admin/redirects/${r.id}` : '/admin/redirects', body);
          notice = res.message;
          draw();
        } catch (err) {
          error.textContent = err instanceof Problem ? err.message : 'Something went wrong. Please try again.';
          error.hidden = false;
          submit.disabled = false;
        }
      } },
      h('div', { class: 'ad-visit-filters' },
        isShort
          ? field(from.id, 'Short link', h('span', { class: 'ad-prefix' }, h('span', { class: 'ad-muted' }, data.short_base), from), 'Lower case words joined by hyphens.')
          : field(from.id, 'Old address', from, 'An address on this site that no longer has a page.'),
        field(to.id, 'Goes to', to, 'A page of this site, starting with /, or a whole address on another site.')),
      isShort ? h('div', { class: 'ad-visit-filters' },
        field(src.id, 'Source', src), field(med.id, 'Medium', med),
        field(camp.id, 'Campaign', h('span', {}, camp, h('datalist', { id: `${p}-cl` }, opts.themes.map((t) => h('option', { value: t }))))),
        field(content.id, 'Content (optional)', content)) : null,
      isShort ? h('p', { class: 'ad-muted ad-source' }, 'The tags are added to the page’s address when someone uses the link, so the Visitors section shows which post brought them. A source, a medium and a campaign, or none.') : null,
      h('div', { class: 'ad-visit-filters' }, field(note.id, 'What it’s for (optional)', note), field(why.id, 'Reason, for the admin log (optional)', why)),
      h('div', { class: 'ad-check' }, perm, h('label', { for: perm.id }, isShort
        ? 'Permanent (301). Leave it unticked so the link can point somewhere else later.'
        : 'Permanent (301), so search engines move the old address’s place to the new one. Untick for a temporary one (302).')),
      error,
      h('div', { class: 'ad-row' }, submit, onCancel ? btn('Cancel', onCancel) : null));
      return form;
    };

    const copy = (r) => btn('Copy', async () => {
      try {
        await navigator.clipboard.writeText(r.address);
        tell(`Copied ${r.address}`);
      } catch (err) {
        window.prompt('Copy the link:', r.address); // eslint-disable-line no-alert
      }
    });

    const tagsOf = (r) => [r.utm_source, r.utm_medium, r.utm_campaign, r.utm_content].filter(Boolean);

    const row = (r) => {
      const cell = h('td', { class: 'ad-sub-actions' });
      const editing = h('tr', { class: 'ad-edit-row', hidden: true }, h('td', { colspan: 4 }));
      cell.append(h('div', { class: 'ad-row' },
        btn('Change', () => {
          editing.hidden = !editing.hidden;
          if (!editing.hidden) {
            editing.firstChild.replaceChildren(editor(r.kind, r, () => { editing.hidden = true; }));
            editing.querySelector('input').focus();
          }
        }),
        btn('Delete', () => ask(cell, {
          label: 'Delete it', danger: true,
          warn: `${r.from_path} stops going anywhere and shows the “not found” page instead.${r.uses ? ` It has been used ${plural(r.uses, 'time')}.` : ''}`,
          run: async ({ reason }) => { const res = await api('DELETE', `/admin/redirects/${r.id}`, { reason }); notice = res.message; draw(); },
        }), 'danger')),
      h('div', { class: 'ad-slot' }));
      return [h('tr', {},
        h('td', {}, h('b', {}, r.from_path), ' ', copy(r),
          h('div', { class: 'ad-source' }, tag(r.permanent ? 'Permanent' : 'Temporary')),
          r.note ? h('div', { class: 'ad-muted ad-source' }, r.note) : null),
        h('td', {}, h('a', { href: r.lands_on, target: '_blank', rel: 'noopener' }, r.to_url),
          tagsOf(r).length ? h('div', { class: 'ad-muted ad-source' }, `Tags: ${tagsOf(r).join(' · ')}`) : null),
        h('td', { class: 'ad-num' }, num(r.uses),
          h('div', { class: 'ad-muted ad-source' }, `${num(r.uses_week)} in 7 days`),
          r.last_used_at ? h('div', { class: 'ad-muted ad-source' }, 'Last ', time(r.last_used_at)) : null,
          r.bot_uses ? h('div', { class: 'ad-muted ad-source' }, `plus ${plural(r.bot_uses, 'bot')}`) : null),
        cell), editing];
    };

    const table = (rows, first) => h('div', { class: 'ad-scroll' }, h('table', { class: 'ad-log ad-subs ad-redirects' },
      h('thead', {}, h('tr', {}, [first, 'Goes to', 'Uses', ''].map((t) => h('th', { scope: 'col' }, t)))),
      h('tbody', {}, rows.map(row))));

    const tile = (n, label) => h('li', { class: 'ad-tile' }, h('div', {}, h('span', { class: 'ad-tile__n' }, num(n)), h('span', { class: 'ad-tile__label' }, label)));
    const adder = (summary, kind) => h('details', { class: 'ad-more ad-add' }, h('summary', {}, summary), editor(kind));

    return {
      title: 'Redirects and short links',
      body: [
        h('p', { class: 'ad-muted' }, 'Short links (', h('code', {}, '/go/…'), ') are for posts: each lands on its page with the post’s tags added. Redirects send an old address to a page of the site or another site. Both only work for addresses that aren’t pages of the site, and the visitor’s own ?… part is passed on. Uses by people and by bots (link previews and checkers) are counted apart. Every change is in the admin log and the audit trail.'),
        h('ul', { class: 'ad-tiles' },
          tile(data.short_links.length, 'Short links'),
          tile(data.redirects.length, 'Redirects'),
          tile(data.uses_week, 'Uses in the last 7 days')),
        h('h2', {}, 'Short links'),
        adder('Add a short link', 'short'),
        data.short_links.length ? table(data.short_links, 'Short link') : h('p', { class: 'ad-muted' }, 'None yet.'),
        h('h2', {}, 'Redirects'),
        adder('Add a redirect', 'old'),
        data.redirects.length ? table(data.redirects, 'Old address') : h('p', { class: 'ad-muted' }, 'None yet.'),
      ],
    };
  };

  // ---- Admin log ----------------------------------------------------------------------------------------------------

  const ACTIONS = {
    'post.hide': 'Hid a post', 'post.restore': 'Restored a post', 'post.approve': 'Approved a held post',
    'post.reject': 'Rejected a held post', 'post.dismiss_reports': 'Dismissed reports on a post', 'post.edit': 'Edited a post',
    'post.delete': 'Deleted a post', 'topic.pin': 'Pinned a topic', 'topic.unpin': 'Unpinned a topic',
    'topic.lock': 'Locked a topic', 'topic.unlock': 'Unlocked a topic', 'topic.hide': 'Hid a topic',
    'topic.restore': 'Restored a topic', 'topic.edit': 'Edited a topic’s title', 'topic.delete': 'Deleted a topic',
    'user.ban': 'Banned an account', 'user.unban': 'Unbanned an account',
    'error.fixed': 'Marked an error fixed', 'error.reopen': 'Reopened an error', 'error.delete': 'Deleted an error',
    'subscriber.add': 'Added someone to the newsletter', 'subscriber.unsubscribe': 'Unsubscribed someone from the newsletter',
    'subscriber.delete': 'Deleted a newsletter subscriber',
    'redirect.add': 'Added a redirect or short link', 'redirect.edit': 'Changed a redirect or short link',
    'redirect.delete': 'Deleted a redirect or short link',
  };

  const target = (e) => {
    if (e.action.endsWith('.delete')) return `${e.target_type} ${e.target_id}`;
    const href = { post: `/admin/comments?post=${e.target_id}`, topic: `/admin/comments?topic=${e.target_id}`,
      user: `/admin/users?user=${e.target_id}`, error: `/admin/errors?error=${e.target_id}`,
      subscriber: `/admin/newsletter?subscriber=${e.target_id}`, redirect: '/admin/redirects' }[e.target_type];
    return href ? link(href, `${e.target_type} ${e.target_id}`) : e.target_type || '';
  };

  const detailText = (e) => {
    const d = e.details || {};
    const out = [];
    if (d.matched_list) out.push('the words matched the exclusion list');
    if (d.message) out.push(d.message);
    if (d.address) out.push(`${d.address} → ${d.to}`);
    if (d.posts_hidden) out.push(`${plural(d.posts_hidden, 'post')} hidden`);
    if (e.action === 'topic.delete' && d.posts !== undefined) out.push(plural(d.posts, 'post'));
    if (d.status && !e.action.endsWith('.delete')) out.push(`now ${d.status === 'live' ? 'up' : d.status === 'held' ? 'waiting for approval' : 'hidden'}`);
    return out.join(', ');
  };

  const log = async (params) => {
    const page = Number(params.page) || 1;
    const data = await api('GET', `/admin/log${query({ page })}`);
    const table = h('table', { class: 'ad-log' },
      h('thead', {}, h('tr', {}, h('th', { scope: 'col' }, 'When'), h('th', { scope: 'col' }, 'What'), h('th', { scope: 'col' }, 'Reason'))),
      h('tbody', {}, data.entries.map((e) => h('tr', {},
        h('td', {}, time(e.created_at)),
        h('td', {}, ACTIONS[e.action] || e.action, ' (', target(e), ')', detailText(e) ? h('span', { class: 'ad-muted' }, `: ${detailText(e)}`) : null,
          e.admin && e.admin !== me.display_name && e.admin !== me.email ? h('span', { class: 'ad-muted' }, ` by ${e.admin}`) : null),
        h('td', {}, e.reason || h('span', { class: 'ad-muted' }, 'None given'))))));
    return {
      title: 'Admin log',
      body: [h('p', { class: 'ad-muted' }, 'Every change made in the admin, newest first.'),
        data.entries.length ? h('div', { class: 'ad-scroll' }, table) : h('p', { class: 'ad-muted' }, 'Nothing yet.'),
        pager(page, data.more, (n) => `/admin/log${query({ page: n })}`)],
    };
  };

  // ---- Audit trail --------------------------------------------------------------------------------------------------

  const CHANGES = { INSERT: 'Added', UPDATE: 'Changed', DELETE: 'Deleted', TRUNCATE: 'Emptied' };

  // a value as it was stored, short enough for the table (the whole of it is in its title)
  const shown = (v) => {
    if (v === null || v === undefined) return h('span', { class: 'ad-muted' }, 'empty');
    if (typeof v === 'string' && /^\d{4}-\d\d-\d\dT\d\d:\d\d/.test(v)) return h('time', { datetime: v, title: v }, when(v));
    const s = typeof v === 'string' ? v : JSON.stringify(v);
    return s.length > 160 ? h('span', { title: s }, `${s.slice(0, 160)}…`) : s;
  };

  const fieldList = (pairs) => h('dl', { class: 'ad-fields' }, pairs.map(([k, v]) => [h('dt', {}, k), h('dd', {}, v)]));

  const changeDetail = (e) => {
    if (e.forgotten_at) return h('span', { class: 'ad-muted' }, `Wiped ${when(e.forgotten_at)}: the account was deleted.`);
    if (e.action === 'TRUNCATE') return h('span', { class: 'ad-muted' }, 'Every row removed at once.');
    if (e.action === 'UPDATE') {
      return fieldList((e.changed || []).map((k) => [k, h('span', {}, shown((e.old || {})[k]), ' → ', shown((e.new || {})[k]))]));
    }
    const data = (e.action === 'INSERT' ? e.new : e.old) || {};
    const keys = Object.keys(data);
    return h('details', { class: 'ad-more' }, h('summary', {}, plural(keys.length, 'field')),
      fieldList(keys.map((k) => [k, shown(data[k])])));
  };

  const auditWho = (e) => {
    if (e.actor_id) return link(`/admin/audit${query({ person: e.actor_id })}`, e.actor || `Account ${e.actor_id} (deleted)`);
    return h('span', { class: 'ad-muted' }, e.source && e.source.startsWith('database') ? 'Directly in the database' : e.source === 'migration' ? 'A migration' : 'Not signed in');
  };

  const audit = async (params) => {
    const page = Number(params.page) || 1;
    const filters = { q: params.q, table: params.table, action: params.action, row: params.row, person: params.person, since: params.since, until: params.until };
    const data = await api('GET', `/admin/audit${query({ ...filters, page })}`);
    const field = (id, label, input) => h('div', { class: 'ad-field' }, h('label', { for: id }, label), input);
    const q = h('input', { id: 'ad-aq', class: 'ad-input', type: 'search', maxlength: 100, autocomplete: 'off', placeholder: 'Any word, value, address or name' });
    q.value = params.q || '';
    const table = h('select', { id: 'ad-at', class: 'ad-input' }, h('option', { value: '' }, 'Every table'),
      data.tables.map((t) => h('option', { value: t }, t)));
    table.value = params.table || '';
    const action = h('select', { id: 'ad-aa', class: 'ad-input' }, h('option', { value: '' }, 'Any change'),
      Object.entries(CHANGES).map(([k, label]) => h('option', { value: k }, label)));
    action.value = params.action || '';
    const since = h('input', { id: 'ad-as', class: 'ad-input', type: 'date' });
    since.value = params.since || '';
    const until = h('input', { id: 'ad-au', class: 'ad-input', type: 'date' });
    until.value = params.until || '';
    const form = h('form', { class: 'ad-search ad-filters', role: 'search', onsubmit: (e) => {
      e.preventDefault();
      go(`/admin/audit${query({ q: q.value.trim(), table: table.value, action: action.value, row: params.row, person: params.person, since: since.value, until: until.value })}`);
    } },
    field('ad-aq', 'Search', q), field('ad-at', 'Table', table), field('ad-aa', 'Change', action),
    field('ad-as', 'From', since), field('ad-au', 'To', until),
    h('div', { class: 'ad-row ad-filters__go' }, h('button', { type: 'submit', class: 'ad-btn ad-btn--go' }, 'Search'),
      Object.values(filters).some(Boolean) ? link('/admin/audit', 'Clear') : null));
    const narrowed = [
      params.person ? `changes by or to account ${params.person}` : null,
      params.row ? `${params.table || 'row'} ${params.row}` : null,
    ].filter(Boolean);
    const tableEl = h('table', { class: 'ad-log ad-audit' },
      h('thead', {}, h('tr', {}, ['When', 'Change', 'Row', 'Who', 'What changed'].map((t) => h('th', { scope: 'col' }, t)))),
      h('tbody', {}, data.entries.map((e) => h('tr', {},
        h('td', {}, time(e.at)),
        h('td', {}, CHANGES[e.action] || e.action),
        h('td', {}, link(`/admin/audit${query({ table: e.table })}`, e.table), e.row_id ? [' ', link(`/admin/audit${query({ table: e.table, row: e.row_id })}`, e.row_id)] : null),
        h('td', {}, auditWho(e), e.source && !e.source.startsWith('database') && e.source !== 'migration' ? h('div', { class: 'ad-muted ad-source' }, e.source) : null),
        h('td', {}, changeDetail(e))))));
    return {
      title: 'Audit trail',
      body: [
        h('p', { class: 'ad-muted' }, 'Every row added, changed or deleted in every table, newest first, recorded by the database itself. Secrets such as sign-in tokens show as “(hidden)”. When someone deletes their account, what their rows held is wiped here too.'),
        form,
        narrowed.length ? h('p', {}, `Showing ${narrowed.join(', ')}. `, link('/admin/audit', 'Show everything')) : null,
        data.entries.length ? h('div', { class: 'ad-scroll' }, tableEl) : h('p', { class: 'ad-muted' }, Object.values(filters).some(Boolean) ? 'Nothing matches that.' : 'Nothing yet.'),
        pager(page, data.more, (n) => `/admin/audit${query({ ...filters, page: n })}`),
      ],
    };
  };

  const VIEWS = {
    overview, comments, users, errors: siteErrors, visitors, newsletter, redirects: redirectsView, log, audit,
    missing: async () => ({ title: 'Not here', body: [h('p', {}, 'That admin page isn’t here. ', link('/admin', 'Go to the overview'), '.')] }),
  };

  draw();
})();
