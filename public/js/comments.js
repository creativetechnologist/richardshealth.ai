/* Forum (plan phase 4, 4 Dec 2026): drawn into the forum page from the site app (/api/...).
   These addresses all load the same page (Caddyfile, serve.py), and this script shows the right part:
     /comments                    the boards, and search
     /comments/<board>            a board's topics, and starting a topic
     /comments/<board>/<topic>    a topic's posts, and replying
     /comments/search?q=...       search results
     /comments/account            signing in, and your account
   What people write only ever goes on the page as text, never as HTML. Web addresses in posts become links marked
   rel="nofollow ugc", which tells search engines Richard didn't add them. */
(() => {
  const root = document.getElementById('cm');
  const page = document.getElementById('comments');
  if (!root || !page) return;
  const HOME = '/comments';
  const ADVICE = 'health-advice';
  const SITE = 'Richard’s Health';
  let me = null; // the reader, from /api/me
  const told = (who) => { document.dispatchEvent(new CustomEvent('hd:me', { detail: who })); return who; }; // the top bar (top.js) shows who is signed in
  let providers = null; // the other ways to sign in that are switched on (Google, Microsoft, LinkedIn, Facebook), from /api/auth/providers
  // Ways to sign in labelled "Coming soon" and left out of the "continue with ..." sentence. Facebook until Meta
  // approves the app for Live (6 Dec 2026): take it out of this list then.
  const SOON = new Set(['facebook']);
  let drawn = 0; // each draw's number, so a late answer for a page the reader has left is ignored
  let flash = ''; // said at the top of the next page drawn (after posting, signing out and so on)

  // ---- building the page safely: text is always added as text ----------------------------------------------------
  const h = (tag, attrs, ...kids) => {
    const el = document.createElement(tag);
    Object.entries(attrs || {}).forEach(([k, v]) => {
      if (v === null || v === undefined || v === false) return;
      if (k === 'class') el.className = v;
      else if (k.startsWith('on')) el.addEventListener(k.slice(2), v);
      else el.setAttribute(k, v === true ? '' : v);
    });
    kids.flat(Infinity).forEach((kid) => {
      if (kid !== null && kid !== undefined && kid !== false) el.append(kid instanceof Node ? kid : String(kid));
    });
    return el;
  };
  const enc = encodeURIComponent;
  const add = (el, ...kids) => { el.append(...kids.flat().filter(Boolean)); return el; };
  const count = (n, word) => `${n} ${word}${n === 1 ? '' : 's'}`;

  // web addresses in a post become links; everything else stays text
  const URLS = /\bhttps?:\/\/[^\s<>"]+/gi;
  const linked = (text) => {
    const out = [];
    let at = 0;
    for (const m of (text || '').matchAll(URLS)) {
      let url = m[0].replace(/[.,;:!?'"’”]+$/, '');
      if (url.endsWith(')') && !url.includes('(')) url = url.slice(0, -1);
      let ok = false;
      try { ok = ['http:', 'https:'].includes(new URL(url).protocol); } catch (e) { /* not an address */ }
      if (!ok) continue;
      out.push(text.slice(at, m.index), h('a', { href: url, rel: 'nofollow ugc noopener noreferrer', target: '_blank' }, url));
      at = m.index + url.length;
    }
    out.push((text || '').slice(at));
    return out;
  };

  const DAY = new Intl.DateTimeFormat('en-GB', { day: 'numeric', month: 'short', year: 'numeric' });
  const TIME = new Intl.DateTimeFormat('en-GB', { hour: '2-digit', minute: '2-digit' });
  const OR = new Intl.ListFormat('en-GB', { type: 'disjunction' }); // "Google, Microsoft or Facebook"
  const when = (iso) => {
    if (!iso) return null;
    const d = new Date(iso);
    const today = new Date();
    const yesterday = new Date(today);
    yesterday.setDate(today.getDate() - 1);
    const day = d.toDateString() === today.toDateString() ? 'today'
      : d.toDateString() === yesterday.toDateString() ? 'yesterday' : null;
    return h('time', { datetime: iso }, day ? `${day} at ${TIME.format(d)}` : DAY.format(d));
  };

  // ---- talking to the site app ----------------------------------------------------------------------------------
  class Problem extends Error {
    constructor(status, message) { super(message); this.status = status; }
  }
  const DOWN = 'The forum isn’t available just now. Please try again in a few minutes.';
  const api = async (method, path, body) => {
    // the header tells the site app the request comes from the site's own pages
    const headers = { Accept: 'application/json', 'X-Requested-With': 'richardshealth' };
    const opts = { method, headers, credentials: 'same-origin', cache: 'no-store' };
    if (body !== undefined) {
      headers['Content-Type'] = 'application/json';
      opts.body = JSON.stringify(body);
    }
    let res;
    try { res = await fetch(`/api${path}`, opts); } catch (e) { throw new Problem(0, 'Your connection seems to be down. Please try again.'); }
    let data = null;
    try { data = await res.json(); } catch (e) { /* not JSON: the site's own answer when the site app is down */ }
    if (!res.ok) {
      const said = data && data.error;
      throw new Problem(res.status, said || (res.status >= 500 ? DOWN : 'Something went wrong. Please try again.'));
    }
    return data;
  };

  // ---- the parts of the page that stay put: the bar, the message box, and a line for screen readers --------------
  const bar = h('div', { class: 'hd-cm__bar' });
  const note = h('p', { class: 'hd-cm__flash' });
  const live = h('p', { class: 'hd-cm__sr', role: 'status' });
  const view = h('div', { class: 'hd-cm__view' });
  const tell = (text) => { // for screen readers
    live.textContent = '';
    if (text) setTimeout(() => { live.textContent = text; }, 50);
  };
  const say = (text) => { // at the top of the comments, after moving to another part of them
    note.textContent = text || '';
    note.hidden = !text;
    tell(text);
  };
  // beside the thing that changed, so it's seen where the reader is looking
  const noteIn = (el, text) => {
    el.querySelectorAll(':scope > .hd-cm__done').forEach((old) => old.remove());
    el.append(h('p', { class: 'hd-cm__done' }, text));
    tell(text);
  };

  // ---- addresses --------------------------------------------------------------------------------------------------
  const parse = () => {
    const path = location.pathname.replace(/\/+$/, '');
    if (path !== HOME && !path.startsWith(`${HOME}/`)) return null;
    let parts;
    try { parts = path.slice(HOME.length).split('/').filter(Boolean).map(decodeURIComponent); } catch (e) { return { name: 'missing' }; }
    const q = new URLSearchParams(location.search);
    const n = Math.min(1000, Math.max(1, parseInt(q.get('page'), 10) || 1));
    if (!parts.length) return { name: 'boards' };
    if (parts.length === 1 && parts[0] === 'search') return { name: 'search', q: q.get('q') || '', page: n };
    if (parts.length === 1 && parts[0] === 'account') return { name: 'account' };
    if (parts.length === 1) return { name: 'board', board: parts[0], page: n };
    if (parts.length === 2) return { name: 'topic', board: parts[0], topic: parts[1], page: n, paged: q.has('page') };
    return { name: 'missing' };
  };
  const paged = (url, n) => (n > 1 ? `${url}${url.includes('?') ? '&' : '?'}page=${n}` : url);
  const go = (url) => {
    if (url !== location.pathname + location.search + location.hash) {
      try { history.pushState({ hdPage: 'comments' }, '', url); } catch (e) { location.assign(url); return; }
    }
    draw({ moved: true });
  };

  // ---- small shared pieces ----------------------------------------------------------------------------------------
  const btn = (text, onclick, kind) => h('button', { type: 'button', class: `hd-cm__btn${kind ? ` hd-cm__btn--${kind}` : ''}`, onclick }, text);
  const act = (text, onclick, attrs) => h('button', { type: 'button', class: 'hd-cm__act', onclick, ...attrs }, text);
  const row = (...kids) => h('div', { class: 'hd-cm__row' }, kids);
  const field = (label, control, hint) => {
    if (hint) control.setAttribute('aria-describedby', `${control.id}-hint`);
    return h('div', { class: 'hd-cm__field' }, h('label', { for: control.id }, label),
      hint ? h('p', { class: 'hd-cm__hint', id: `${control.id}-hint` }, hint) : null, control);
  };
  // a box bots fill in and people never see; posts that arrive with it filled are refused
  const trap = () => h('div', { class: 'hd-cm__trap', 'aria-hidden': 'true' },
    h('label', {}, 'Leave this empty', h('input', { type: 'text', name: 'website', tabindex: '-1', autocomplete: 'off' })));
  const slot = () => h('div', { class: 'hd-cm__slot' });
  // under the box for a new topic or reply: posts are public, and the rules are in the terms of use
  const postHint = () => ['Plain text. Web addresses become links. Posts are public, so please keep to the ',
    h('a', { href: '/terms-of-use' }, 'rules for the forum'), '.'];
  const fail = (where, message) => where.replaceChildren(h('p', { class: 'hd-cm__error', role: 'alert' }, message));
  // sends a form once, whatever happens to the buttons; a problem is shown in the form's slot
  const send = async (form, where, work) => {
    if (form.getAttribute('aria-busy') === 'true') return;
    form.setAttribute('aria-busy', 'true');
    where.replaceChildren();
    try { await work(); } catch (err) { fail(where, err.message); } finally { form.removeAttribute('aria-busy'); }
  };
  const focusOn = (el) => {
    if (!el) return;
    if (!el.hasAttribute('tabindex') && !/^(A|BUTTON|INPUT|TEXTAREA|SELECT)$/.test(el.tagName)) el.tabIndex = -1;
    el.focus({ preventScroll: true });
  };
  const tags = (t) => [
    t.pinned ? h('span', { class: 'hd-cm__tag' }, 'Pinned') : null,
    t.locked ? h('span', { class: 'hd-cm__tag' }, 'Closed') : null,
    t.held ? h('span', { class: 'hd-cm__tag hd-cm__tag--held' }, 'Waiting for approval') : null,
  ];
  const adviceNote = () => h('p', { class: 'hd-callout hd-cm__advice' },
    'Posts here are people’s own experience, not medical advice, and they go up without being checked first. Read the ',
    h('a', { href: '/medical-disclaimer', 'data-page-link': 'medical-disclaimer' }, 'medical disclaimer'),
    ', and talk to your GP before changing any medicine or treatment.');
  const pager = (n, pages, url, more) => {
    const next = more !== undefined ? more : n < pages;
    if (n <= 1 && !next) return null;
    return h('nav', { class: 'hd-cm__pager', 'aria-label': 'More pages' },
      n > 1 ? h('a', { class: 'hd-cm__btn', href: url(n - 1) }, 'Previous page') : null,
      h('span', {}, pages ? `Page ${n} of ${pages}` : `Page ${n}`),
      next ? h('a', { class: 'hd-cm__btn', href: url(n + 1) }, 'Next page') : null);
  };

  // ---- signing in, and choosing a name ----------------------------------------------------------------------------
  const signInBox = (heading) => {
    const box = h('div', { class: 'hd-cm__card' });
    const email = h('input', { type: 'email', id: 'cm-email', name: 'email', autocomplete: 'email', required: true, maxlength: 254 });
    const where = slot();
    const form = h('form', {
      class: 'hd-cm__form',
      onsubmit: (e) => {
        e.preventDefault();
        send(form, where, async () => {
          const res = await api('POST', '/auth/email-link', { email: email.value.trim(), next: location.pathname + location.search });
          const done = h('h3', {}, 'Check your email');
          box.replaceChildren(done, h('p', {}, res.message),
            h('p', { class: 'hd-cm__hint' }, 'The link brings you back to this page. If nothing arrives in a few minutes, check your spam folder.'));
          focusOn(done);
        });
      },
    }, field('Email address', email), where, row(h('button', { type: 'submit', class: 'hd-cm__btn hd-cm__btn--go' }, 'Email me a sign-in link')));
    const back = enc(location.pathname + location.search);
    const others = (providers || []).map((p) => h('a', { class: 'hd-cm__btn', href: `${p.start}?next=${back}` }, `Continue with ${p.name}`,
      SOON.has(p.id) ? [' ', h('span', { class: 'hd-cm__tag hd-cm__tag--soon' }, 'Coming soon')] : null));
    const ready = (providers || []).filter((p) => !SOON.has(p.id)).map((p) => p.name);
    add(box, heading ? h('h3', {}, heading) : null,
      others.length
        ? [h('p', { class: 'hd-cm__hint' }, `No password needed: ${ready.length ? `continue with ${OR.format(ready)}, or ` : ''}have a sign-in link emailed to you. You stay signed in on this device for 30 days. Your email address is never shown on the site.`),
          h('div', { class: 'hd-cm__providers' }, others), h('p', { class: 'hd-cm__or' }, 'Or use your email address')]
        : h('p', { class: 'hd-cm__hint' }, 'No password needed. You’ll get an email with a link that signs you in on this device for 30 days. Your email address is never shown on the site.'),
      form,
      h('p', { class: 'hd-cm__hint' }, 'By signing in, you agree to the ', h('a', { href: '/terms-of-use' }, 'terms of use'),
        ', which include the rules for the forum. The ', h('a', { href: '/privacy-policy' }, 'privacy policy'), ' says what the site keeps about you.'));
    return box;
  };
  // the newsletter (site-app/app/newsletter.py): asked when signing up, ticked to start with, and on the account page
  const FREQS = [['weekly', 'Weekly'], ['monthly', 'Monthly'], ['occasional', 'Occasionally']];
  const SAYS = { weekly: 'about once a week', monthly: 'about once a month', occasional: 'only when there’s big news' };
  const newsletterBits = (id, on, freq) => {
    const box = h('input', { type: 'checkbox', id: `${id}-on` });
    box.checked = on;
    const radios = FREQS.map(([value, name]) => {
      const r = h('input', { type: 'radio', name: `${id}-freq`, value });
      r.checked = value === (freq || 'monthly');
      return h('label', { class: 'hd-cm__chip' }, r, h('span', {}, name));
    });
    const group = h('fieldset', { class: 'hd-cm__freq' }, h('legend', {}, 'How often?'), radios);
    const sync = () => { group.disabled = !box.checked; };
    box.addEventListener('change', sync);
    sync();
    return {
      box, group,
      value: () => (group.querySelector('input:checked') || {}).value || 'monthly',
      el: h('div', { class: 'hd-cm__news' },
        h('div', { class: 'hd-cm__check' }, box, h('label', { for: box.id },
          'Send me the Richard’s Health newsletter: new readings, and what’s working and what isn’t. Every email has a one-click unsubscribe.')),
        group),
    };
  };
  const nameForm = (label, submitText, done, news) => {
    const name = h('input', { id: 'cm-name', name: 'display_name', required: true, minlength: 2, maxlength: 40, autocomplete: 'nickname' });
    name.value = (me && me.display_name) || '';
    const where = slot();
    const form = h('form', {
      class: 'hd-cm__form',
      onsubmit: (e) => {
        e.preventDefault();
        send(form, where, async () => {
          const changes = { display_name: name.value };
          if (news) Object.assign(changes, { newsletter: news.box.checked, newsletter_frequency: news.value(), newsletter_source: 'sign-up' });
          me = told(await api('PATCH', '/me', changes));
          done();
        });
      },
    }, field(label, name, '2 to 40 letters, numbers, spaces and . ’ - _. This is the name people see on your posts.'),
    news ? news.el : null,
    where, row(h('button', { type: 'submit', class: 'hd-cm__btn hd-cm__btn--go' }, submitText)));
    return form;
  };
  const nameBox = () => h('div', { class: 'hd-cm__card' }, h('h3', {}, 'Choose a display name'),
    nameForm('Display name', 'Save my name', () => {
      flash = `Thanks, ${me.display_name}. You can post now.${me.newsletter ? ` You’re on the newsletter too, and will hear from Richard Smith ${SAYS[me.newsletter_frequency]}.` : ''}`;
      draw();
    }, newsletterBits('cm-signup-nl', me.newsletter !== false || !me.newsletter_frequency, me.newsletter_frequency)));
  // what someone needs before they can post: signed in, then a name
  const notReady = (heading) => {
    if (!me || !me.signed_in) return signInBox(heading);
    if (me.needs_display_name) return nameBox();
    return null;
  };

  // ---- the boards -------------------------------------------------------------------------------------------------
  const searchForm = (q) => {
    const input = h('input', { type: 'search', id: 'cm-q', name: 'q', required: true, minlength: 2, maxlength: 200, placeholder: 'Search the forum' });
    input.value = q || '';
    return h('form', {
      class: 'hd-cm__search', role: 'search',
      onsubmit: (e) => { e.preventDefault(); go(`${HOME}/search?q=${enc(input.value.trim())}`); },
    }, h('label', { for: 'cm-q', class: 'hd-cm__sr' }, 'Search the forum'), input,
    h('button', { type: 'submit', class: 'hd-cm__btn' }, 'Search'));
  };

  const boardsView = async () => {
    const data = await api('GET', '/boards');
    return {
      crumbs: [],
      body: [
        h('div', { class: 'hd-cm__head' }, h('h2', {}, 'Boards'), searchForm('')),
        h('ul', { class: 'hd-cm__boards' }, data.boards.map((b) => h('li', { class: 'hd-cm__board' },
          h('h3', {}, h('a', { href: b.url }, b.name)),
          h('p', {}, b.description),
          h('p', { class: 'hd-cm__meta' }, count(b.topics, 'topic'), b.last_post_at ? [', last post ', when(b.last_post_at)] : null)))),
      ],
    };
  };

  const startTopic = (b) => {
    const waiting = notReady('Sign in to start a topic');
    if (waiting) return waiting;
    const title = h('input', { id: 'cm-title', name: 'title', required: true, minlength: 5, maxlength: 120, autocomplete: 'off' });
    const body = h('textarea', { id: 'cm-body', name: 'body', required: true, maxlength: 10000, rows: 7 });
    const where = slot();
    const open = h('button', { type: 'button', class: 'hd-cm__btn hd-cm__btn--go', 'aria-expanded': 'false', 'aria-controls': 'cm-new' }, 'Start a topic');
    const form = h('form', {
      class: 'hd-cm__form hd-cm__card', id: 'cm-new', hidden: true,
      onsubmit: (e) => {
        e.preventDefault();
        send(form, where, async () => {
          const res = await api('POST', `/boards/${enc(b.slug)}/topics`, { title: title.value, body: body.value, website: form.elements.website.value });
          flash = res.message;
          go(res.topic.url);
        });
      },
    }, h('h3', {}, `Start a topic in ${b.name}`), field('Title', title, '5 to 120 characters.'),
    field('What would you like to say?', body, postHint()), trap(), where,
    row(h('button', { type: 'submit', class: 'hd-cm__btn hd-cm__btn--go' }, 'Post topic'),
      btn('Cancel', () => { form.hidden = true; open.hidden = false; open.setAttribute('aria-expanded', 'false'); open.focus(); })));
    open.addEventListener('click', () => { form.hidden = false; open.hidden = true; open.setAttribute('aria-expanded', 'true'); title.focus(); });
    return h('div', { class: 'hd-cm__start' }, open, form);
  };

  const boardView = async (r) => {
    const data = await api('GET', `/boards/${enc(r.board)}?page=${r.page}`);
    const b = data.board;
    return {
      title: [b.name], crumbs: [{ name: b.name }],
      body: [
        h('div', { class: 'hd-cm__head' }, h('div', { class: 'hd-cm__headtext' }, h('h2', {}, b.name), h('p', { class: 'hd-cm__sub' }, b.description))),
        b.slug === ADVICE ? adviceNote() : null,
        startTopic(b),
        data.topics.length
          ? h('ul', { class: 'hd-cm__topics' }, data.topics.map((t) => h('li', { class: 'hd-cm__topic' },
            h('h3', {}, h('a', { href: t.url }, t.title)),
            h('p', { class: 'hd-cm__meta' }, tags(t), `${t.author}, ${count(t.posts, 'post')}, last post `, when(t.last_post_at)))))
          : h('p', { class: 'hd-cm__note' }, 'No topics yet. Why not start the first one?'),
        pager(data.page, data.pages, (n) => paged(b.url, n)),
      ],
    };
  };

  // ---- a topic ------------------------------------------------------------------------------------------------------
  const quoteOf = (q, t) => {
    if (q.unavailable) return h('blockquote', { class: 'hd-cm__quote' }, 'Quoting a post that’s no longer here.');
    return h('blockquote', { class: 'hd-cm__quote' },
      h('p', { class: 'hd-cm__quoteby' }, h('a', { href: `${t.url}#post-${q.post_id}` }, `${q.author} wrote:`)),
      h('p', {}, q.excerpt));
  };

  const postItem = (start, ctx) => {
    const li = h('li', { class: 'hd-cm__post', id: `post-${start.id}`, tabindex: '-1' });
    const { t } = ctx;
    // mode: null, 'edit', 'delete' or 'report'
    const paint = (p, mode = null) => {
      li.className = `hd-cm__post${p.deleted ? ' is-deleted' : ''}`;
      if (p.deleted) {
        li.replaceChildren(h('p', { class: 'hd-cm__note' }, 'This post was deleted by its author.'));
        return;
      }
      const by = h('div', { class: 'hd-cm__by' }, h('h3', {}, p.author), when(p.created_at),
        p.edited_at ? h('span', {}, 'edited') : null,
        p.held ? h('span', { class: 'hd-cm__tag hd-cm__tag--held' }, 'Waiting for approval: only you can see this') : null);
      const likes = h('span', { class: 'hd-cm__likes' }, p.likes ? count(p.likes, 'like') : '');
      const parts = [by, p.quote ? quoteOf(p.quote, t) : null];

      if (mode === 'edit') {
        const box = h('textarea', { id: `cm-edit-${p.id}`, required: true, maxlength: 10000, rows: 7 });
        box.value = p.body;
        const where = slot();
        const form = h('form', {
          class: 'hd-cm__form',
          onsubmit: (e) => {
            e.preventDefault();
            send(form, where, async () => {
              const res = await api('PATCH', `/posts/${p.id}`, { body: box.value });
              paint(res.post);
              noteIn(li, res.message);
              focusOn(li);
            });
          },
        }, field('Edit your post', box), where,
        row(h('button', { type: 'submit', class: 'hd-cm__btn hd-cm__btn--go' }, 'Save changes'), btn('Cancel', () => { paint(p); focusOn(li); })));
        li.replaceChildren(...parts.filter(Boolean), form);
        box.focus();
        return;
      }

      const acts = h('div', { class: 'hd-cm__actions' });
      if (mode === 'delete') {
        const where = slot();
        const yes = btn('Delete it', async () => {
          if (yes.getAttribute('aria-busy') === 'true') return;
          yes.setAttribute('aria-busy', 'true');
          try {
            const res = await api('DELETE', `/posts/${p.id}`);
            if (res.topic_deleted) {
              flash = 'Your topic has been deleted.';
              go(ctx.b.url);
              return;
            }
            paint({ ...p, deleted: true });
            tell('Your post has been deleted.');
            focusOn(li);
          } catch (err) {
            fail(where, err.message);
          } finally {
            yes.removeAttribute('aria-busy');
          }
        }, 'danger');
        const ask = h('p', { class: 'hd-cm__ask' },
          p.id === t.first_post_id ? 'Delete this post? If nobody has replied, the whole topic goes. This can’t be undone.' : 'Delete this post? This can’t be undone.');
        acts.append(ask, yes, btn('Keep it', () => { paint(p); focusOn(li); }), where);
        li.replaceChildren(...parts.filter(Boolean), h('div', { class: 'hd-cm__text' }, linked(p.body)), acts);
        yes.focus();
        return;
      }

      // likes: anyone signed in can like someone else's live post
      if (me && me.signed_in && !p.mine && !p.held) {
        const like = act('Like', async () => {
          try {
            const res = await api(p.liked ? 'DELETE' : 'PUT', `/posts/${p.id}/like`);
            p.likes = res.likes;
            p.liked = res.liked;
            like.setAttribute('aria-pressed', String(p.liked));
            likes.textContent = p.likes ? count(p.likes, 'like') : '';
          } catch (err) { noteIn(li, err.message); }
        }, { 'aria-pressed': String(Boolean(p.liked)), class: 'hd-cm__act hd-cm__like' });
        acts.append(like);
      }
      acts.append(likes);
      if (ctx.reply.quote && !p.held) acts.append(act('Quote', () => ctx.reply.quote(p)));
      if (!p.mine && !p.held) acts.append(act('Report', () => paint(p, 'report')));
      if (p.mine) acts.append(act('Edit', () => paint(p, 'edit')), act('Delete', () => paint(p, 'delete')));
      if (me && me.admin) acts.append(h('a', { class: 'hd-cm__act', href: `/admin/comments?post=${p.id}` }, 'Moderate'));
      li.replaceChildren(...parts.filter(Boolean), h('div', { class: 'hd-cm__text' }, linked(p.body)), acts);

      if (mode === 'report') {
        const why = h('textarea', { id: `cm-why-${p.id}`, required: true, minlength: 3, maxlength: 1000, rows: 3 });
        const where = slot();
        const form = h('form', {
          class: 'hd-cm__form hd-cm__card hd-cm__report',
          onsubmit: (e) => {
            e.preventDefault();
            send(form, where, async () => {
              const res = await api('POST', `/posts/${p.id}/reports`, { reason: why.value, website: form.elements.website.value });
              paint(p);
              noteIn(li, res.message);
              focusOn(li);
            });
          },
        }, field('What’s wrong with this post?', why, 'Only Richard Smith sees this.'), trap(), where,
        row(h('button', { type: 'submit', class: 'hd-cm__btn hd-cm__btn--go' }, 'Send report'), btn('Cancel', () => { paint(p); focusOn(li); })));
        li.append(form);
        why.focus();
      }
    };
    paint(start);
    return li;
  };

  const replyBox = (ctx) => {
    const { t } = ctx;
    if (t.locked) return { el: h('p', { class: 'hd-cm__note' }, 'This topic is closed to new replies.') };
    if (t.held) return { el: h('p', { class: 'hd-cm__note' }, 'Replies open once Richard Smith has approved this topic.') };
    const waiting = notReady('Sign in to reply');
    if (waiting) return { el: waiting };
    let quoting = null;
    const body = h('textarea', { id: 'cm-reply', name: 'body', required: true, maxlength: 10000, rows: 6 });
    const showing = h('div', { class: 'hd-cm__quoting' });
    const setQuote = (p) => {
      quoting = p;
      showing.replaceChildren(...(p ? [
        h('blockquote', { class: 'hd-cm__quote' }, h('p', { class: 'hd-cm__quoteby' }, `Quoting ${p.author}:`),
          h('p', {}, p.body.length > 200 ? `${p.body.slice(0, 200).trimEnd()}…` : p.body)),
        act('Don’t quote', () => { setQuote(null); body.focus(); }),
      ] : []));
    };
    const where = slot();
    const form = h('form', {
      class: 'hd-cm__form hd-cm__card hd-cm__reply', id: 'cm-reply-form',
      onsubmit: (e) => {
        e.preventDefault();
        send(form, where, async () => {
          const res = await api('POST', `/topics/${t.id}/posts`,
            { body: body.value, quoted_post_id: quoting ? quoting.id : null, website: form.elements.website.value });
          flash = res.message;
          go(`${t.url}#post-${res.post.id}`);
        });
      },
    }, h('h3', {}, 'Reply'), showing, field('Your reply', body, postHint()), trap(), where,
    row(h('button', { type: 'submit', class: 'hd-cm__btn hd-cm__btn--go' }, 'Post reply')));
    return {
      el: form,
      quote: (p) => {
        setQuote(p);
        form.scrollIntoView({ block: 'center' });
        body.focus({ preventScroll: true });
      },
    };
  };

  const topicHead = (ctx) => {
    const { t, b } = ctx;
    const head = h('div', { class: 'hd-cm__head' });
    const paint = (editing) => {
      if (editing) {
        const title = h('input', { id: 'cm-retitle', required: true, minlength: 5, maxlength: 120, autocomplete: 'off' });
        title.value = t.title;
        const where = slot();
        const form = h('form', {
          class: 'hd-cm__form hd-cm__headtext',
          onsubmit: (e) => {
            e.preventDefault();
            send(form, where, async () => {
              const res = await api('PATCH', `/topics/${t.id}`, { title: title.value });
              Object.assign(t, res.topic);
              paint(false);
              setTitle([t.title, b.name]);
              noteIn(head.querySelector('.hd-cm__headtext'), res.message);
              focusOn(head.querySelector('h2'));
            });
          },
        }, field('Topic title', title, '5 to 120 characters. The topic’s web address stays the same.'), where,
        row(h('button', { type: 'submit', class: 'hd-cm__btn hd-cm__btn--go' }, 'Save title'), btn('Cancel', () => { paint(false); focusOn(head.querySelector('h2')); })));
        head.replaceChildren(form);
        title.focus();
        return;
      }
      head.replaceChildren(h('div', { class: 'hd-cm__headtext' },
        h('h2', {}, t.title),
        h('p', { class: 'hd-cm__meta' }, tags(t), `Started by ${t.author} in ${b.name}, `, when(t.created_at)),
        t.mine && me && me.display_name ? row(act('Edit title', () => paint(true))) : null));
    };
    paint(false);
    return head;
  };

  const topicView = async (r) => {
    const target = /^#post-(\d+)$/.exec(location.hash);
    const q = new URLSearchParams({ page: r.page });
    if (target && !r.paged) q.set('post', target[1]); // the page that post is on
    const data = await api('GET', `/boards/${enc(r.board)}/topics/${enc(r.topic)}?${q}`);
    const ctx = { t: data.topic, b: data.board };
    ctx.reply = replyBox(ctx);
    return {
      title: [ctx.t.title, ctx.b.name], crumbs: [{ name: ctx.b.name, url: ctx.b.url }, { name: ctx.t.title }],
      body: [
        topicHead(ctx),
        ctx.b.slug === ADVICE ? adviceNote() : null,
        h('ol', { class: 'hd-cm__posts' }, data.posts.map((p) => postItem(p, ctx))),
        pager(data.page, data.pages, (n) => paged(ctx.t.url, n)),
        ctx.reply.el,
      ],
    };
  };

  // ---- search -------------------------------------------------------------------------------------------------------
  const searchView = async (r) => {
    const words = r.q.trim();
    const head = h('div', { class: 'hd-cm__head' }, h('h2', {}, 'Search'), searchForm(words));
    if (words.length < 2) return { title: ['Search'], crumbs: [{ name: 'Search' }], body: [head] };
    const data = await api('GET', `/search?q=${enc(words)}&page=${r.page}`);
    return {
      title: [`Search: ${words}`], crumbs: [{ name: 'Search' }],
      body: [
        head,
        data.results.length
          ? h('ol', { class: 'hd-cm__topics hd-cm__results' }, data.results.map((x) => h('li', { class: 'hd-cm__topic' },
            h('h3', {}, h('a', { href: x.url }, x.topic)),
            h('p', { class: 'hd-cm__meta' }, `${x.board}, ${x.author}, `, when(x.created_at)),
            h('p', { class: 'hd-cm__excerpt' }, x.excerpt.map((piece) => (piece.match ? h('mark', {}, piece.text) : piece.text))))))
          : h('p', { class: 'hd-cm__note' }, `Nothing matched “${words}”.`),
        pager(data.page, 0, (n) => paged(`${HOME}/search?q=${enc(words)}`, n), data.more),
      ],
    };
  };

  // ---- your account ---------------------------------------------------------------------------------------------
  const accountView = async () => {
    if (!me || !me.signed_in) {
      return { title: ['Sign in'], crumbs: [{ name: 'Sign in' }], body: [h('h2', {}, 'Sign in'), signInBox(null)] };
    }
    const emails = h('input', { type: 'checkbox', id: 'cm-emails' });
    emails.checked = Boolean(me.reply_emails);
    const nameCard = h('section', { class: 'hd-cm__card', 'aria-labelledby': 'cm-name-h' });
    const emailsCard = h('section', { class: 'hd-cm__card', 'aria-labelledby': 'cm-emails-h' });
    const newsCard = h('section', { class: 'hd-cm__card', 'aria-labelledby': 'cm-news-h' });
    const news = newsletterBits('cm-nl', Boolean(me.newsletter), me.newsletter_frequency);
    const saveNews = async (e) => {
      try {
        me = told(await api('PATCH', '/me', { newsletter: news.box.checked, newsletter_frequency: news.value() }));
        noteIn(newsCard, me.newsletter ? `You’re on the newsletter, and will hear from Richard Smith ${SAYS[me.newsletter_frequency]}.` : 'You’re off the newsletter.');
      } catch (err) {
        if (e.target === news.box) { news.box.checked = !news.box.checked; news.group.disabled = !news.box.checked; }
        noteIn(newsCard, err.message);
      }
    };
    news.box.addEventListener('change', saveNews);
    news.group.addEventListener('change', saveNews);
    const outCard = h('section', { class: 'hd-cm__card', 'aria-labelledby': 'cm-out-h' });
    emails.addEventListener('change', async () => {
      try {
        me = told(await api('PATCH', '/me', { reply_emails: emails.checked }));
        noteIn(emailsCard, me.reply_emails ? 'Reply emails are on.' : 'Reply emails are off.');
      } catch (err) {
        emails.checked = !emails.checked;
        noteIn(emailsCard, err.message);
      }
    });
    const goneSlot = slot();
    const gone = h('div', { class: 'hd-cm__row' });
    const askToDelete = () => {
      const yes = btn('Yes, delete my account', async () => {
        try {
          const res = await api('DELETE', '/me', { confirm: true });
          me = told({ signed_in: false });
          flash = res.message;
          go(HOME);
        } catch (err) { fail(goneSlot, err.message); }
      }, 'danger');
      gone.replaceChildren(h('p', { class: 'hd-cm__ask' }, 'Are you sure? This can’t be undone.'), yes,
        btn('Keep my account', () => { gone.replaceChildren(deleteBtn); deleteBtn.focus(); }));
      yes.focus();
    };
    const deleteBtn = btn('Delete my account', askToDelete);
    gone.append(deleteBtn);
    return {
      title: ['Your account'], crumbs: [{ name: 'Your account' }],
      body: [
        h('div', { class: 'hd-cm__head' }, h('div', { class: 'hd-cm__headtext' }, h('h2', {}, 'Your account'),
          h('p', { class: 'hd-cm__sub' }, `Signed in as ${me.email}. Only you see this address.`))),
        add(nameCard, h('h3', { id: 'cm-name-h' }, 'Display name'),
          nameForm('Name shown on your posts', 'Save name', () => {
            noteIn(nameCard, `Your display name is now ${me.display_name}.`);
            bar.replaceChildren(...barParts(lastCrumbs).filter(Boolean));
          })),
        add(emailsCard, h('h3', { id: 'cm-emails-h' }, 'Reply emails'),
          h('div', { class: 'hd-cm__check' }, emails,
            h('label', { for: 'cm-emails' }, 'Email me when someone replies to a topic I started, or quotes me. At most one email per topic every half an hour.'))),
        add(newsCard, h('h3', { id: 'cm-news-h' }, 'Newsletter'), news.el),
        add(outCard, h('h3', { id: 'cm-out-h' }, 'Sign out'),
          h('p', { class: 'hd-cm__hint' }, 'Signs you out on this device.'),
          row(btn('Sign out', async () => {
            try {
              await api('POST', '/auth/sign-out');
              me = told({ signed_in: false });
              flash = 'You’ve signed out.';
              go(HOME);
            } catch (err) { noteIn(outCard, err.message); }
          }))),
        me.admin ? h('section', { class: 'hd-cm__card', 'aria-labelledby': 'cm-admin-h' }, h('h3', { id: 'cm-admin-h' }, 'Site admin'),
          h('p', { class: 'hd-cm__hint' }, 'You’re signed in to the site admin until your session ends.'),
          row(h('a', { class: 'hd-cm__btn', href: '/admin' }, 'Open the admin'))) : null,
        h('section', { class: 'hd-cm__card', 'aria-labelledby': 'cm-gone-h' }, h('h3', { id: 'cm-gone-h' }, 'Delete your account'),
          h('p', { class: 'hd-cm__hint' }, 'Deletes your account and everything you’ve posted, for good.'), gone, goneSlot),
      ],
    };
  };

  // ---- when something goes wrong ----------------------------------------------------------------------------------
  const problemView = (err) => {
    if (!(err instanceof Problem)) console.error('[comments]', err); // a mistake in this script, not the site app
    if (err.status === 404) {
      return {
        title: ['Not found'], crumbs: [{ name: 'Not found' }],
        body: [h('h2', {}, 'That isn’t here'), h('p', { class: 'hd-cm__note' }, 'It may have been deleted, or the address may be wrong.'),
          row(h('a', { class: 'hd-cm__btn', href: HOME }, 'See all the boards'))],
      };
    }
    return {
      title: ['Forum'], crumbs: [],
      body: [h('h2', {}, 'The forum isn’t available just now'),
        h('p', { class: 'hd-cm__note' }, err instanceof Problem ? err.message : 'Something went wrong. Please try again.'),
        row(btn('Try again', () => draw({ moved: true })))],
    };
  };

  // ---- drawing the page -------------------------------------------------------------------------------------------
  const VIEWS = { boards: boardsView, board: boardView, topic: topicView, search: searchView, account: accountView };
  let lastCrumbs = [];
  const barParts = (crumbs) => {
    const trail = crumbs.length ? h('nav', { class: 'hd-cm__crumbs', 'aria-label': 'Breadcrumb' }, h('ol', {},
      h('li', {}, h('a', { href: HOME }, 'Forum')),
      crumbs.map((c) => h('li', {}, c.url ? h('a', { href: c.url }, c.name) : h('span', { 'aria-current': 'page' }, c.name))))) : null;
    const here = location.pathname === `${HOME}/account`;
    const who = !me ? null : me.signed_in
      ? h('p', { class: 'hd-cm__me' }, 'Signed in as ', h('b', {}, me.display_name || me.email), '. ',
        here ? null : h('a', { href: `${HOME}/account` }, 'Your account'))
      : here ? null : h('p', { class: 'hd-cm__me' }, h('a', { href: `${HOME}/account` }, 'Sign in'));
    return [trail, who];
  };
  const setTitle = (parts) => {
    const routes = window.HD_ROUTES || {};
    const own = routes.comments || {};
    document.title = parts && parts.length ? `${parts.join(' | ')} | ${SITE}` : (own.title || `Forum | ${SITE}`);
    const canonical = document.head.querySelector('link[rel="canonical"]');
    if (canonical) canonical.href = `${own.origin || location.origin}${location.pathname.replace(/\/+$/, '') || HOME}`;
  };
  // after drawing: a link to one post (#post-123) shows that post
  const showTarget = () => {
    const m = /^#post-(\d+)$/.exec(location.hash);
    const el = m && document.getElementById(`post-${m[1]}`);
    if (!el) return false;
    el.classList.add('is-target');
    el.scrollIntoView({ block: 'start' });
    focusOn(el);
    return true;
  };

  async function draw({ moved = false } = {}) {
    const r = parse();
    if (!r) return;
    const mine = ++drawn;
    if (!view.isConnected) root.replaceChildren(bar, note, live, view);
    root.setAttribute('aria-busy', 'true');
    let out;
    try {
      if (!me) me = told(await api('GET', '/me'));
      if (!me.signed_in && providers === null) providers = await api('GET', '/auth/providers').then((res) => res.providers, () => []);
      out = r.name === 'missing' ? problemView(new Problem(404, '')) : await VIEWS[r.name](r);
    } catch (err) {
      out = problemView(err);
    }
    if (mine !== drawn) return; // the reader has gone somewhere else meanwhile
    root.removeAttribute('aria-busy');
    lastCrumbs = out.crumbs;
    bar.replaceChildren(...barParts(out.crumbs).filter(Boolean));
    view.replaceChildren(...out.body.filter(Boolean));
    say(flash);
    flash = '';
    setTitle(out.title);
    if (showTarget() || !moved) return;
    if (root.getBoundingClientRect().top < (parseFloat(getComputedStyle(root).scrollMarginTop) || 0)) root.scrollIntoView({ block: 'start' });
    focusOn(view.querySelector('h2'));
  }

  // links inside the comments open in place; Cmd- or Ctrl-click still opens a new tab
  root.addEventListener('click', (e) => {
    const a = e.target.closest('a[href]');
    if (!a || e.defaultPrevented || a.target || a.hasAttribute('data-page-link')) return;
    if (e.button !== 0 || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey) return;
    const url = new URL(a.href, location.href);
    if (url.origin !== location.origin || (url.pathname !== HOME && !url.pathname.startsWith(`${HOME}/`))) return;
    e.preventDefault();
    go(url.pathname + url.search + url.hash);
  });
  // the menu, the "Go to the forum" buttons, and Back and Forward (pages.js)
  document.addEventListener('hd:page', (e) => { if (e.detail && e.detail.id === 'comments') draw(); });
  if (!page.hidden && parse()) draw();
})();
