# Site comments: build plan

Written 4 Dec 2026 from [site-comments-feature.md](site-comments-feature.md). Status: approved by Richard on 4 Dec 2026 (decisions at the end). Phases 1 to 6 are built; each phase below says how it went.

## How it fits together

```
Visitor's browser
   │  richardshealth.ai (one address for everything)
   ▼
Caddy (the existing site service on Railway)
   ├─ /, /contact, /comments, /admin …   static pages, as now
   └─ /api/…                             passed through to ▼
                                         Site app (new Railway service, Python)
                                            └─ PostgreSQL (new Railway database)
                                            └─ Postmark (sign-in links, reply emails, alerts)
                                            └─ Google, Microsoft, LinkedIn, Facebook sign-in
```

- **One admin for the whole site.** /admin is the admin system for all of richardshealth.ai, not just the comments (Richard, 4 Dec 2026). Comment moderation is its first section, and it's built so later sections slot in with the same sign-in, menu and admin log. The new service is therefore called the site app, not a comments app.

- **The pages stay part of the existing site.** /comments is a new page in index.html, with the same menu, footer and look as every other page. A new `comments.js` draws the boards, topics and forms, and talks to the site app for the data. Topic addresses such as /comments/site/love-the-charts load the same page, and `comments.js` shows the right topic.
- **The site app is a small Python service (FastAPI)** with SQLAlchemy and Alembic for the database, the providers' standard OpenID Connect sign-in (written in the app itself, without Authlib: see phase 5), and the email service's API for emails. It lives in a new `site-app/` folder in this repo and is deployed as its own Railway service.
- **Caddy passes `/api/*` to the app** over Railway's private network, so visitors only ever see richardshealth.ai. The sign-in cookie therefore belongs to the site itself (no third-party cookies).
- **The site's own image never includes the app.** `site-app/` is added to `.dockerignore`, as `docs/` already is, so its code and settings are never served as files.

## The publishing guardrail applies to comments

Richard's standing rule is that nothing about the medicines on the publishing exclusion list is ever published on the site. Visitors' comments are published on the site, so:

- Every new or edited post, topic title and display name is checked against the exclusion terms. A matching post or topic title is **held for Richard's approval** instead of going live, and Richard gets an alert. A matching display name is refused. This is the one exception to "everything goes live at once" (agreed by Richard, 4 Dec 2026).
- The terms are given to the site app as a Railway variable, copied from `publish_exclusions.txt`. They are never committed to this repo.
- Held and hidden posts are never sent to visitors' browsers at all. The app leaves them out of what it returns; the page doesn't hide them with CSS.

## Data (PostgreSQL)

| Table | Holds |
|---|---|
| users | display name, email (never shown), admin flag, banned date, reply-email setting |
| identities | which sign-in provider accounts belong to which user |
| login_links | one-time email sign-in links (stored hashed, valid 15 minutes, used once) |
| sessions | who is signed in (stored hashed, about 30 days) |
| boards | Site, Technical, My health, Health advice |
| topics | board, title, address, author, pinned, locked, hidden |
| posts | topic, author, text, quoted post, held, hidden, edited and deleted dates, search index |
| likes | one per person per post |
| reports | which post, who reported it, why, when it was dealt with |
| admin_log | every admin action anywhere on the site, with the date and the reason |

Search uses PostgreSQL's own full-text search, so no extra service is needed.

## Phases

Each phase ends with something working on Railway. The site keeps its password until the launch phase, so everything can be tried on the real hosting without the public seeing it.

### Phase 0: accounts and settings (Richard, with step-by-step help from Claude)

- Add a PostgreSQL database and an empty second service to the Railway project.
- Open a Postmark account and verify richardshealth.ai with it (a few DNS records). Postmark reviews new accounts before they can email anyone outside your own domain, so ask for approval early. All the site's emails (sign-in links, reply emails, alerts) go through its transactional stream.
- Developer apps for the sign-in providers can wait until phase 5.

### Phase 1: the site app's foundations

Done 4 Dec 2026: built, tested on Richard's Mac, and running on Railway.

- `site-app/` folder: the app, database migrations, tests and its own Dockerfile.
- The tables above, created by migrations that run on each deploy.
- A health check, and Caddy passing `/api/*` to the app.
- Local running: `serve.py` passes `/api/*` to the app running on this Mac with a local PostgreSQL, so the local preview works the same way as live. If the app isn't running, the comments page says comments aren't available right now.

### Phase 2: signing in with an email link

- Enter an email address, get a link, click it, and you're signed in for about 30 days.
- Choose a display name on first sign-in.
- Sign out, change your display name, turn reply emails on or off, and delete your account and all your comments.
- Limits on how many links one address or one connection can ask for, so the form can't be used to flood someone's inbox.

Built 4 Dec 2026 and tested on Richard's Mac (73 tests, plus signing in end to end through `serve.py`). How it works:

- The emailed link opens a page with a "Sign in" button; only pressing it uses the link up. Some email systems open links to scan them, which would otherwise use them up before the person clicks.
- Links work once, for 15 minutes. Signed in lasts 30 days. Only scrambled (hashed) copies of links and sign-in cookies are stored, so a copy of the database can't be used to sign in. Sign-in links, with the email address and IP they were asked from, are deleted after a week.
- Limits: 3 links per address in 15 minutes, 10 a day, and 10 an hour from one connection. Caddy tells the app the visitor's address in a way the visitor can't fake.
- The sign-in cookie can't be read by scripts, is only sent over HTTPS, and isn't sent with requests started by other sites. Every change must come from the site's own pages.
- Display names: 2 to 40 letters, numbers, spaces and . ' - _, unique whatever the capitals. Names that could pass for Richard or the site's staff are refused. A name that matches the exclusion list is refused rather than held, because a name can't sensibly wait for approval.
- If the exclusion list isn't set, names can't be chosen at all: nothing is published unchecked.
- On Railway it needs `POSTMARK_SERVER_TOKEN` and `PUBLISH_EXCLUSIONS` (see [site-app/README.md](../site-app/README.md)). Until then, asking for a link says signing in isn't switched on yet.

### Phase 3: the forum

- Four boards. Start a topic, reply, quote the post you're replying to.
- Edit or delete your own posts (marked "edited").
- Likes, with a count.
- Search across all comments.
- "Report this" on every post.
- Reply emails, each with a one-click link to turn them off.
- Posting limits and a hidden form field that catches bots.
- The exclusion-list check from the guardrail section.
- Plain text with links only. Links get `rel="nofollow ugc"`, which tells search engines they weren't added by Richard.

Built 4 Dec 2026 and tested on Richard's Mac (128 tests, plus the forum end to end through `serve.py` with the real exclusion list). This is the part of the site app that stores and serves comments; nobody can see it until the pages in phase 4. How it works:

- A post (or a topic title) that matches the exclusion list is held: its author sees it marked "waiting for approval", and nobody else sees it, finds it in search or gets an email about it. Editing a post checks it again. A topic's web address is made once from its title and never changes, so if the title matches, the address is a plain "topic" one instead.
- Editing marks a post "edited". Deleting a post leaves "(deleted)" in its place so the replies still make sense, and takes its likes with it. Deleting the only post in a topic deletes the topic. Deleting an account deletes all its posts, and any topic left with none.
- Quotes must be of a post people can see, in the same topic.
- You can't like your own post. Anyone can report a post, signed in or not; a signed-in person can't report the same post again while their first report is open.
- Search looks through everyone's live posts and topic titles, and shows a snippet with the matching words marked.
- Limits: one post every 15 seconds, 8 in 10 minutes and 50 a day; 3 new topics an hour and 10 a day; 10 reports an hour from one person or one connection. A hidden form field catches bots that fill in every box.
- Reply emails go to the topic's author and to anyone quoted, never to the person replying. At most one per person per topic every 30 minutes, so a busy topic doesn't flood anyone. Each email has a link to turn them off, and the header that lets email apps show their own "Unsubscribe" button.
- Suspended accounts can read but can't post, like or report, and get no emails.
- Posts are stored and sent as plain text. The pages in phase 4 turn web addresses into links with `rel="nofollow ugc"`.

### Phase 4: the pages

- A "Comments" page in index.html, added to `PAGES` in build_pages.py so /comments has its own title and description.
- "Comment on the site" in the side menu, and a button on every page.
- `comments.js` and `comments.css`, following the site's existing look, light and dark.
- A note at the top of Health advice linking to the medical disclaimer.
- Caddy sends /comments/... addresses to the comments page.
- Works with a keyboard and a screen reader, as the accessibility statement promises.
- Topic pages stay out of search results and the sitemap for now (the open question in the feature doc). The /comments page itself is listed.

Built 4 Dec 2026 and tried in the browser on Richard's Mac, light and dark, at desktop and phone widths: signing in, choosing a name, starting a topic, replying with a quote, liking, reporting, editing, deleting, search, the account page, signing out and deleting an account. How it works:

- One Comments page, with its own address in the menu under "The site". `comments.js` draws the part the address asks for: `/comments` (the boards and a search box), `/comments/<board>`, `/comments/<board>/<topic>`, `/comments/search?q=…` and `/comments/account` (signing in, your name, reply emails, signing out and deleting your account). Links between them, and Back and Forward, work without reloading the page.
- Caddy (and `serve.py` on the Mac) answer every `/comments/…` address with the Comments page, marked "noindex" so search engines leave topics out for now. `/comments` itself is in the sitemap and llms.txt. The Comments page loads its files from the site's root, so it works at any depth.
- A "What do you think?" band with a "Comment on the site" button sits above the footer on every page except Comments itself.
- Signing in happens where you are: the form to start a topic or reply asks for your email first, the emailed link brings you back to the same page, and the form then asks for a display name before your first post.
- Everything people write goes on the page as text, never as HTML, so nobody can add their own code or styling. Web addresses become links with `rel="nofollow ugc"`, opening in a new tab.
- Held posts show only to their author, marked "Waiting for approval: only you can see this". Health advice, and every topic in it, starts with a note that posts aren't medical advice, linking to the medical disclaimer.
- A link to one post (in a reply email or a search result) opens the right page of the topic and shows that post. The site app gained `?post=<id>` for this.
- For keyboards and screen readers: every control is a real button, link or labelled field; moving to another part of the comments puts the focus on its heading; messages are announced; deleting asks first, with the focus on the choice; nothing depends on hovering.

### Phase 5: the site admin, alerts and Google sign-in

- Google sign-in comes first in this phase, moved from phase 6 (4 Dec 2026): the admin needs a sign-in with 2-step verification before it can be built.
- The site admin at /admin, only for Richard's account (his email is set as a Railway variable). The page itself is an empty frame: the site app checks who is signed in and sends nothing to anyone else. /admin is kept out of search results, the sitemap and the menu.
- A menu of sections, so more can be added later. The first sections are:
  - **Comments:** hide, restore, edit or delete posts; pin and lock topics; deal with reports; approve or reject held posts.
  - **Users:** see accounts, and ban or unban people.
  - **Admin log:** every action taken in any section.
- Because this admin controls the whole site, it is locked down harder than an ordinary account: admin sessions last 12 hours rather than 30 days, and the admin account signs in only with a method that has 2-step verification (for example Richard's Google account), not an email link alone.
- An email to Richard for each new comment, report and held post, linking straight to it in the admin page.

Built 5 Dec 2026. Tested with a made-up Google (the real one needs Richard's Google Cloud client: see site-app/README.md), and tried in the browser at desktop and phone widths: signing in to the admin, approving, editing a title and approving, hiding a reported post, banning with posts hidden, the log, and "Continue with Google" on the Comments page. How it works:

- **Google sign-in** (`site-app/app/oauth.py`) is OpenID Connect with PKCE, written in the app rather than with Authlib: about 200 lines, nothing extra to install or keep up to date, and the same code will take Microsoft and LinkedIn in phase 6. A sign-in lasts 10 minutes, works once, and only finishes in the browser that started it (so nobody can sign someone else in to an account of theirs). The ID token comes straight from Google over HTTPS, which is what proves it's Google's; the app checks it's for this site, unexpired, carries the sign-in's nonce, and has an email address Google has verified. The Google account then joins the account with that address, or makes one.
- **The admin's sign-in.** Only a Google sign-in with the account in `ADMIN_EMAIL` gives an admin session, and it lasts 12 hours. The same address signing in with an email link gets an ordinary session that can't open the admin. The app can't see whether a Google account has 2-Step Verification, so the README asks Richard to turn it on for that account. While signed in to the admin, Richard is also signed in to the comments as himself (for the same 12 hours), with a "Moderate" link on every post and an admin card on his account page.
- **The admin page** (`admin.html`, `admin.js`, `admin.css`) is an empty frame at /admin; everything comes from `/api/admin/*` (`site-app/app/admin.py`), which answers only that admin session. Caddy (and `serve.py`) send /admin/… addresses to it, marked noindex and never cached. It isn't in the menu, the sitemap or llms.txt. Sections: an Overview of what needs doing, Comments (lists of posts waiting for approval, reported, recent and hidden, plus one post, one topic or one person's posts), Users, and the Admin log. Every change goes in the admin log, with an optional reason.
- **Held posts and the guardrail.** Approving words that still match the publishing exclusion list needs a tick box saying the post isn't about the medicines on that list; the log records that it matched. The usual way through is to edit the words (or title) first, then approve. Editing a held post never publishes it by itself, and restoring a hidden post or editing a live one checks the words again, so the admin never publishes a match without that tick. Rejecting leaves a post hidden, from its author too.
- **Moderating.** Hide and restore posts (hiding an opening post hides its topic); edit words and titles; delete a reply, or a whole topic, for good; pin, lock, hide and restore topics; dismiss reports, and hiding a reported post deals with its reports. Ban an account (signed out at once, optionally with all their posts hidden) and unban it; the admin's own account can't be banned.
- **Alerts** go to `ALERT_EMAIL` (or `ADMIN_EMAIL`) for each new topic, reply, report and held post, each with a link straight to it in the admin. An alert about a held post never includes its words or its topic's title; a report's reason is left out if it matches the exclusion list. Richard's own posts don't alert him. Approving a held post doesn't send reply emails.
- **"Continue with Google"** appears in every sign-in box on the Comments page once Google is switched on; until then the boxes offer the email link only, as before.

### Phase 6: Microsoft, LinkedIn and Facebook sign-in

- Google is already done in phase 5. The others follow one at a time, each behind its own Railway variables, so a provider can be switched off without a code change.
- A provider account is joined to an existing user only when the provider says the email address is verified. Otherwise the person confirms by email link first.
- What each provider asks for:
  - **Google:** an OAuth client in Google Cloud.
  - **Microsoft:** an app registration in Microsoft Entra, set to allow personal and work accounts.
  - **LinkedIn:** a LinkedIn developer app with "Sign In with LinkedIn using OpenID Connect". LinkedIn asks for the app to be linked to a LinkedIn company page.
  - **Facebook:** a Meta developer app with Facebook Login. Meta asks for a privacy policy link and a way for people to delete their data (account deletion from phase 2 covers this).

Built 5 Dec 2026. Tested with made-up providers (the real ones need Richard's developer apps: see site-app/README.md, which has the steps for each), and tried in the browser: the four buttons on the Comments page at desktop and phone widths, a Facebook first sign-in confirmed by email and then straight in, Facebook without an email address, Microsoft and LinkedIn, and how each shows in the admin's Users list. How it works:

- **One set of routes for all four** (`site-app/app/oauth.py`). Each provider is a few lines describing it, and is on only when its client id and secret are both set. They differ in how the app finds out who signed in: Google and Microsoft send an ID token straight from their token endpoint (checked as in phase 5; Microsoft's issuer must also name the account's own tenant), LinkedIn's userinfo address answers with the access token, and Facebook's Graph API (version 27.0) answers with the access token and its app secret proof. Every sign-in still lasts 10 minutes, works once and finishes only in the browser that started it. LinkedIn and Facebook don't take PKCE from an app like this one, so for them the client secret and that one-browser check do its job.
- **Verified addresses only.** A provider account joins the account with its email address only when the provider says it has verified that address: Google's and LinkedIn's `email_verified`, and Microsoft's `xms_edov` (set only for organisations that have verified their email domain). Facebook never says, so it is never taken on trust.
- **Otherwise, an email link first.** The site emails a link to the address, and the page says so. Opened in the browser that signed in with the provider (marked by a 15-minute cookie), the link signs the person in and joins the provider account, so next time they go straight in. Opened anywhere else, it only signs in. So someone who puts another person's address on their Facebook account gets nowhere: the email goes to the real owner, and using it doesn't join the stranger's account. These emails count towards the same limits as other sign-in links.
- **No email address.** Facebook lets people withhold theirs; the page then offers to ask Facebook again, or to use the email link. Microsoft and LinkedIn accounts without one are pointed to the email link.
- **The admin** still opens only with Google and the address in `ADMIN_EMAIL`, verified by Google. Signing in with any other provider gives an ordinary session, even with that address.
- **Pages.** The sign-in boxes list whichever providers are on ("continue with Google, Microsoft, LinkedIn or Facebook"), with the buttons two to a row, or one on a phone. The admin's Users list names each person's ways of signing in. `/api/health` shows each provider as set or not set.

### Phase 7: policies and launch

- Update the Privacy policy, Cookie policy and Terms of use to cover accounts, comments, the sign-in cookie (needed for the site to work, so no consent is needed for it), the email service and the sign-in providers. Claude drafts, Richard approves, and the words are checked against the exclusion list before publishing.
- Richard checks what the UK Online Safety Act asks of the site (not legal advice).
- Remove the site's password (`basic_auth` in the Caddyfile).
- Update llms.txt and the sitemap.
- Launch checks on live: sign in each way, post, reply, like, search, report, edit, delete an account, and moderate.

Progress (5 Dec 2026):

- **Policies published.** Claude drafted and Richard approved new versions of all three, checked against the exclusion list. The Privacy policy covers accounts, posts, the IP addresses kept to stop misuse, the automatic check that holds some posts (without naming its subjects), reply emails, how long each thing is kept, deleting an account (also Facebook's data-deletion instructions), and Postmark and the sign-in providers. The Cookie policy lists the three sign-in cookies, which need no consent. The Terms of use add the rules for comments (18 or over to post), and reporting and complaints, including appeals. The Comments page's sign-in box links to both, and the post forms link to the rules.
- **To make the policy true:** IP addresses on reports are now cleared after 30 days, and robots.txt keeps crawlers out of /api/.
- **Already done:** the site's password came off on 5 Dec 2026, and llms.txt and the sitemap list the Comments page.
- **Online Safety Act.** Claude drafted the illegal content risk assessment and the children's access assessment for Richard to sign off. [online-safety.md](online-safety.md) has the link, the targets, what to do with illegal content and the standard replies. To match it, the Terms of use gained an "Illegal content" section (how terrorist, child abuse and other illegal content is taken down and reported, and accounts run for proscribed organisations removed), and the message after a report now says Richard looks at it within 2 days.
- **Google sign-in is open to everyone** (6 Dec 2026): the Google Auth Platform app is published, and Google sign-in works on the live site.
- **Facebook** (6 Dec 2026): Meta asked for a business portfolio before the app can go Live. It is connected and in Meta's review; once approved, finish **Publish → Go live** and test with an account that has no role on the app. Meanwhile the Facebook button says "Coming soon" and the sign-in box doesn't offer it; take `facebook` out of `SOON` in comments.js once it's Live.
- **Launch checks on live** (6 Dec 2026): Richard signed in with Google, Microsoft, LinkedIn and the email link, posted a test topic on each board, replied, liked, searched, reported, edited, moderated and deleted, then removed the test topics in the admin; afterwards the boards were empty and search found nothing. Microsoft first failed with "That didn't work": Railway and .env.local held the client secret's ID, not its Value (AADSTS7000215). A new secret's Value fixed it; it expires within 24 months (see site-app/README.md).
- **Online Safety Act assessment signed off** (6 Dec 2026): at Richard's request, Claude made the three open decisions (the comments opened on 5 Dec 2026; fraud stays medium; suicide and serious self-harm stays low) and the 2-day target for reports is confirmed. Next review by 5 Dec 2027, with fraud looked at again in March 2027 ([online-safety.md](online-safety.md)).
- **NCA reporting portal** (6 Dec 2026): registration applied for, waiting for the NCA's approval. The reference is in the risk assessment.
- **Still to do (Richard):** switch the Facebook app to Live and run the same checks with Facebook, and note when the NCA approves the portal registration.

## Later admin sections (after comments launch)

Richard wants these in the site admin too (4 Dec 2026). Each is its own piece of work after comments launch, using the same sign-in, menu and admin log. Each gets its own short plan before it's built.

- **Visitor numbers:** a summary of visits and popular pages from Google Analytics. Needs a Google Cloud service account with read-only access to the Analytics property; the site app keeps its key as a Railway variable.
- **Site notices:** set a banner or announcement shown across the site. Stored in the database; every page asks the site app for the current notice. The wording goes through the exclusion-list check before it can be saved.
- **Page wording:** edit page text in the browser. Today the pages are built on Richard's Mac from index.html and pushed through git, so the admin would save each change back to GitHub (with a token that can only reach this repo), and Railway would rebuild the site from it. Open points: running build_pages.py on deploy rather than only on the Mac, and keeping edits made in the admin and on the Mac from clashing. The biggest of the four.
- **Data and photos:** upload new NHS results, medicine files and masthead photos. Every file is checked against the exclusion list first, the same check as `publish_guard.py`. A file that matches is refused and never stored, as the guardrail requires; it isn't hidden. Open point: how this sits alongside the daily refresh that runs on the Mac.

## Testing

- Automated tests for the site app: sign-in links (expiry, single use), sessions, who can edit what, held and hidden posts never returned to visitors, the exclusion-list check, posting limits and account deletion.
- Each phase is checked in the local preview in the browser before it's pushed.

## Costs

- Railway: a second small service and a PostgreSQL database, billed by usage like the site.
- Email: Postmark's free plan covers 100 emails a month, enough while building and testing. With an alert for every comment plus sign-in links and reply emails, the live site will probably need its cheapest paid plan. Check Postmark's current prices when signing up.
- Sign-in providers: free.

## Decisions (4 Dec 2026)

1. Posts and topic titles that match the exclusion list are held for Richard's approval. Display names that match are refused instead (phase 2).
2. Email goes through Postmark.
3. The admin page is at /admin, and Richard's own email marks the admin account.
4. /admin is the admin system for the whole site, with comment moderation as its first section.
5. Later admin sections: visitor numbers, site notices, page wording, and data and photos. They're built after comments launch.
