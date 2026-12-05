# Site app

The server side of richardshealth.ai: comments, sign-in and the data behind the site admin at /admin. Plan: [docs/site-comments-plan.md](../docs/site-comments-plan.md).

Python (FastAPI), with PostgreSQL. Caddy passes `/api/*` on the site to this app; everything else is still the static site.

- `app/main.py`: starts the app and answers `/api/health`.
- `app/auth.py`: signing in with an email link. `app/oauth.py`: signing in with Google. `app/account.py`: your own account at `/api/me`.
- `app/forum.py`: boards, topics, posts, likes, reports and search. `app/notify.py`: reply emails (and turning them off), and alerts to Richard.
- `app/admin.py`: the site admin's data at `/api/admin/*`. The page itself is `admin.html`, `admin.js` and `admin.css` in the repo's root.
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

## The admin, alerts and Google sign-in (phase 5)

The site admin is at https://richardshealth.ai/admin. Only one account can use it: the Google account named in `ADMIN_EMAIL`, signed in with Google, for 12 hours at a time. That address signing in with an email link gets an ordinary account, not the admin.

### Setting up Google sign-in (once)

In Google Cloud (https://console.cloud.google.com), signed in as yourself:

1. **Create a project** called `Richard's Health` (the project picker at the top, then **New project**).
2. Open **Google Auth Platform** (search for it at the top) and press **Get started**:
   - App name `Richard’s Health`, and your email as the support email.
   - Audience: **External**.
   - Contact email: yours. Agree to the policy and press **Create**.
3. **Branding**: application home page `https://richardshealth.ai`, privacy policy `https://richardshealth.ai/privacy-policy`, terms `https://richardshealth.ai/terms-of-use`, and add `richardshealth.ai` under **Authorised domains**. Save.
4. **Data access**: the site asks only for `openid` and `email`, which Google counts as non-sensitive, so nothing needs adding or reviewing here.
5. **Audience**: while the site still has its password, leave it on **Testing** and add your own Google account under **Test users**. At launch (phase 7), press **Publish app** so anyone can sign in.
6. **Clients → Create client**: type **Web application**, name `richardshealth.ai`. Under **Authorised redirect URIs** add both:
   - `https://richardshealth.ai/api/auth/google/callback`
   - `http://localhost:8000/api/auth/google/callback` (for this Mac)
   Press **Create**, then copy the **Client ID** and **Client secret** straight away (Google may not show the secret again; you can always add a new one).
7. On your Google account (https://myaccount.google.com/security), turn on **2-Step Verification** if it isn't already. The site can't check this itself, and it's what makes the admin's sign-in safer than an email link.

Then, on Railway's `site-app` service, add these variables (raw editor is fine):

- `GOOGLE_CLIENT_ID` and `GOOGLE_CLIENT_SECRET`: from step 6.
- `ADMIN_EMAIL`: the address of the Google account from step 7.
- Optional, `ALERT_EMAIL`: where alerts go, if not to `ADMIN_EMAIL`.

https://richardshealth.ai/api/health then shows `"google": "set"`, `"admin": "set"` and `"alerts": "set"`. Open https://richardshealth.ai/admin and press **Sign in with Google**.

Until `GOOGLE_CLIENT_ID` and `GOOGLE_CLIENT_SECRET` are both set, the site offers the email link only and the admin can't be opened. Removing them switches Google off again without a code change.

### Alerts

An email to `ALERT_EMAIL` (or `ADMIN_EMAIL`) for each new topic, reply, report and held post, linking straight to it in the admin. Alerts about held posts never include the words or the topic's title. Your own posts don't send you alerts.

### On this Mac

Make `site-app/.env.local` (git and Docker both ignore it) with the same three settings, then restart `dev.sh`:

```bash
export GOOGLE_CLIENT_ID="…"
export GOOGLE_CLIENT_SECRET="…"
export ADMIN_EMAIL="you@gmail.com"
```

Then open http://localhost:8000/admin. Restart `serve.py` too after pulling this phase: it now sends `/admin/…` addresses to the admin page. Alerts are printed in the `dev.sh` tab, like sign-in links.

### Approving held posts

A held post matched the publishing exclusion list. The safe way through is to **Edit** the words (or the topic's title) so they no longer match, then **Approve**. Approving words that still match asks you to tick that the post isn't about the medicines on that list, and the admin log records that it matched. Editing a held post never publishes it on its own.
