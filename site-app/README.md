# Site app

The server side of richardshealth.ai: comments, sign-in and the data behind the site admin at /admin. Plan: [docs/site-comments-plan.md](../docs/site-comments-plan.md).

Python (FastAPI), with PostgreSQL. Caddy passes `/api/*` on the site to this app; everything else is still the static site.

- `app/main.py`: starts the app and answers `/api/health`.
- `app/auth.py`: signing in with an email link. `app/account.py`: your own account at `/api/me`.
- `app/forum.py`: boards, topics, posts, likes, reports and search. `app/notify.py`: reply emails, and turning them off.
- `app/guard.py`: the exclusion-list check. `app/mail.py`: sending email through Postmark.
- `app/models.py`: the database tables. `migrations/versions/`: the changes that create them.
- `tests/`: run against their own database, `richardshealth_test`.

## Running it on this Mac

Needs Postgres.app running. The commands below work from any folder.

First time only (already done on Richard's Mac, 4 Dec 2026):

```bash
cd ~/Documents/"Richies Health Data"/dashboard-code/site-app && python3 -m venv .venv && .venv/bin/pip install -r requirements-dev.txt
```

```bash
/opt/homebrew/opt/libpq/bin/createdb -h localhost richardshealth_dev && /opt/homebrew/opt/libpq/bin/createdb -h localhost richardshealth_test
```

Then, each time, two terminal tabs. Leave both running.

1. The site app, on port 8001. It brings the database up to date first, and restarts itself when its code changes:

   ```bash
   sh ~/Documents/"Richies Health Data"/dashboard-code/site-app/dev.sh
   ```

2. The site, on port 8000. It passes `/api/*` to the site app, as Caddy does on the live site:

   ```bash
   cd ~/Documents/"Richies Health Data"/dashboard-code && python3 serve.py
   ```

Then open http://localhost:8000/ for the site, and http://localhost:8000/api/health to see the site app answer through it: `{"ok":true,"database":"ok"}`. Without the site app running, that address answers 503 and the rest of the site works as usual.

Tests (no need to stop either tab):

```bash
cd ~/Documents/"Richies Health Data"/dashboard-code/site-app && .venv/bin/pytest
```

## Changing the tables

Edit `app/models.py`, then from `site-app/`:

```bash
.venv/bin/alembic revision --autogenerate -m "what changed"
```

Read the new file in `migrations/versions/` before committing it. The tests fail if the tables and the migrations disagree. Railway runs the migrations each time the app starts (`start.sh`).

## Setting it up on Railway (once)

In the Railway project that already runs the site:

1. **New → Database → PostgreSQL.**
2. **New → GitHub Repo →** this repo. This makes a second service. In its settings:
   - Name it `site-app` (Caddy finds it at `site-app.railway.internal`).
   - **Root Directory:** `site-app`
   - **Config file path:** `/site-app/railway.json` (the health check at `/api/health`, and only redeploying when `site-app/` changes).
   - **Variables:** `DATABASE_URL` = `${{Postgres.DATABASE_URL}}`, and `PORT` = `8080`.
   - **No public domain.** Visitors reach it only through the site's Caddy, which also keeps the site's password in front of it until launch.
3. Deploy. The deploy log should show `Running upgrade -> 0001`, and the health check should pass.
4. On the site: https://richardshealth.ai/api/health (after the site's password) should show `{"ok":true,"database":"ok"}`.

If the service has a different name or port, set `SITE_APP_URL` on the site's service (for example `my-name.railway.internal:8080`).

## Switching on sign-in (phase 2)

Two more variables on the `site-app` service. https://richardshealth.ai/api/health says whether each is set (never what it is set to): `"email": "postmark"` and `"exclusion_list": "set"`.

1. **`PUBLISH_EXCLUSIONS`:** open `HealthAutoExport_20261114232644/Medicines/publish_exclusions.txt` on the Mac and paste its whole contents in as the value (Railway's raw editor keeps the line breaks). Display names, and later comments, are checked against it. Until it is set, nobody can choose a display name, so nothing is published unchecked. Never commit the terms to this repo. When the file gains a term, update the variable too.
2. **`POSTMARK_SERVER_TOKEN`:** in Postmark:
   - Add richardshealth.ai under **Sender Signatures → Domains**, and add the DKIM and Return-Path records it shows to the domain's DNS. Wait for both to show as verified.
   - Ask Postmark to approve the account (**Request approval**), so it can email addresses outside richardshealth.ai.
   - Copy the token from **Servers → (your server) → API Tokens**.

Optional: `MAIL_FROM` (default `Richard’s Health <hello@richardshealth.ai>`) and `SITE_ORIGIN` (default `https://richardshealth.ai`).

On this Mac, `dev.sh` sets these itself: emails are printed in its terminal tab instead of sent, and the terms come straight from `publish_exclusions.txt`.

## The forum (phase 3)

Nothing new to set up: it uses the same two variables. Without `PUBLISH_EXCLUSIONS`, nobody can post (the app answers that posting isn't switched on yet), so nothing goes up unchecked.

Reply emails link to `/api/reply-emails/off?token=…`, which shows a button to turn them off. Opening the link changes nothing, because some email systems open links to scan them; email apps that offer their own "Unsubscribe" button use the one-click header instead.

On this Mac, reply emails are printed in the `dev.sh` tab, like sign-in links.

## The pages (phase 4)

The comments themselves are part of the static site: the Comments page in `index.html`, drawn by `comments.js` and styled by `comments.css` in the repo's root. To try them, run both tabs above and open http://localhost:8000/comments. To sign in, copy the link printed in the `dev.sh` tab into the browser. After changing `serve.py`, stop it (Ctrl+C) and start it again; it doesn't reload itself.
