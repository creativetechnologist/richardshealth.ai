# Site app

The server side of richardshealth.ai: comments, sign-in and the data behind the site admin at /admin. Plan: [docs/site-comments-plan.md](../docs/site-comments-plan.md).

Python (FastAPI), with PostgreSQL. Caddy passes `/api/*` on the site to this app; everything else is still the static site.

- `app/main.py`: starts the app and answers `/api/health`.
- `app/auth.py`: signing in with an email link. `app/oauth.py`: signing in with Google, Microsoft, LinkedIn or Facebook. `app/account.py`: your own account at `/api/me`.
- `app/forum.py`: boards, topics, posts, likes, reports and search. `app/notify.py`: reply emails (and turning them off), and alerts to Richard.
- `app/alerts.py`: more emails to Richard: each sign-up, display name, like, edit, deletion and account change, and anything that stops someone signing in or posting (at most one email per kind of failure every 10 minutes).
- `app/errors.py`: error watching. Script errors from `errors.js` on every page, and unexpected errors in this app, grouped for the admin's Errors section at `/admin/errors`, with an email for each new one.
- The audit trail: the database records every row added, changed or deleted in every table, with who was signed in and which address made it, in `audit_log` (`migrations/versions/0008_audit_trail.py` explains how). The admin's Audit trail section at `/admin/audit` searches it. New tables are covered automatically, so a new migration needs nothing extra, except `visits`, left out on purpose (`0009_visits.py`): every page view would otherwise be copied into the log. Sign-in tokens and other secrets show as "(hidden)", and deleting an account wipes what the log held from that account's rows.
- `app/visits.py`: visits. `visits.js` on every page posts each page view (including pages the site switches to without loading) to `/api/visits`, with the address it came from, campaign tags, screen, time zone and languages; this app adds the IP address, browser and signed-in account, and works out the source (google, linkedin, chatgpt, (direct)…). The admin's Visitors section at `/admin/visitors` shows the top sources of visits in the last hour, day, week, month or 90 days, then every page view. Visitors who turned analytics off, or send Global Privacy Control, aren't recorded, nor is anything on this Mac unless the page address has `?hd-visits=1`. Rows are kept 14 months.
- `app/newsletter.py`: the newsletter list (6 Dec 2026). People join from the pop-up on every page (`public/js/newsletter.js` and `public/css/newsletter.css`, after 20 seconds on the site, once per browser), when they choose a display name after signing up (ticked to start with), or on their account page, choosing weekly, monthly or occasionally. Each gets a welcome email, and Richard gets an email for every sign-up and unsubscribe. Every email to a subscriber links to `/api/newsletter/manage?token=…` (how often, or unsubscribe) and carries the one-click unsubscribe header. The admin's Newsletter section at `/admin/newsletter` lists them, with a CSV download that includes each person's own manage link. Add `?hd-newsletter=1` to any page to see the pop-up straight away.
- `app/redirects.py`: redirects and short links (19 Dec 2026), set in the admin's Redirects section at `/admin/redirects`. Short links for posts (`/go/hba1c`) land on their page with the post's UTM tags added; redirects send an old address to a page of the site or another site (permanent by default, temporary as an option). Before Caddy shows its 404 page it asks `/api/redirect/<address>` here, so they only ever answer addresses that aren't pages. `/api`, `/admin`, `/comments` and loops are refused. Uses are counted by day in `redirect_uses` (people and bots apart), which the audit trail leaves out like `visits`; every change to `redirects` itself is in the audit trail and the admin log.
- `app/admin.py`: the site admin's data at `/api/admin/*`. The page itself is `public/admin.html`, `public/js/admin.js` and `public/css/admin.css`.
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
   cd ~/Documents/"Richies Health Data"/dashboard-code && python3 tools/serve.py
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

The comments themselves are part of the static site: the Comments page in `public/index.html`, drawn by `public/js/comments.js` and styled by `public/css/comments.css`. To try them, run both tabs above and open http://localhost:8000/comments. To sign in, copy the link printed in the `dev.sh` tab into the browser. After changing `tools/serve.py`, stop it (Ctrl+C) and start it again; it doesn't reload itself.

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

Then open http://localhost:8000/admin. Restart `tools/serve.py` too after pulling this phase: it now sends `/admin/…` addresses to the admin page. Alerts are printed in the `dev.sh` tab, like sign-in links.

### Approving held posts

A held post matched the publishing exclusion list. The safe way through is to **Edit** the words (or the topic's title) so they no longer match, then **Approve**. Approving words that still match asks you to tick that the post isn't about the medicines on that list, and the admin log records that it matched. Editing a held post never publishes it on its own.

## Microsoft, LinkedIn and Facebook sign-in (phase 6)

Each one is switched on by its own pair of Railway variables, and switched off again by removing them, without a code change. The Comments page shows a "Continue with …" button for each one that is on. The admin still opens only with Google.

When someone signs in with one of them for the first time:

- If the provider says it has checked the email address (LinkedIn usually does; Microsoft does for organisations that have verified their email domain), the account joins the one with that address, or makes a new one.
- If not (Facebook never says, and nor do some Microsoft accounts), the site first emails a link to the address. Opening it in the same browser signs them in and joins the provider account, so next time "Continue with …" signs them straight in. Opened in another browser, it signs them in without joining. This stops someone putting another person's address on their Facebook account and signing in as them.
- With no email address at all (Facebook lets people withhold it), they're asked to share it, or to use the email link.

Menus move about in all three portals: if one has, search the portal for the name in bold.

### Microsoft (once)

1. Sign in at https://entra.microsoft.com with your Microsoft account. If it has no directory yet, a free Azure account gives you one.
2. **App registrations → New registration**: name `Richard’s Health`; supported account types **Accounts in any organizational directory and personal Microsoft accounts**; redirect URI platform **Web**, `https://richardshealth.ai/api/auth/microsoft/callback`. Press **Register**.
3. **Authentication**: add a second Web redirect URI, `http://localhost:8000/api/auth/microsoft/callback` (for this Mac). Leave the implicit grant boxes unticked.
4. **Token configuration → Add optional claim**: token type **ID**, tick `email` and `xms_edov`, and say yes if it offers to add the Microsoft Graph `email` permission. `xms_edov` is how Microsoft says an address's domain is verified; without it, every Microsoft account confirms its address by email the first time.
5. **Certificates & secrets → New client secret**: copy its **Value** (not the Secret ID) straight away. Secrets last at most 24 months: put a reminder in your calendar to add a new one (and update Railway) before it runs out, or Microsoft sign-in stops working.
6. **Branding & properties**: home page `https://richardshealth.ai`, terms `https://richardshealth.ai/terms-of-use`, privacy `https://richardshealth.ai/privacy-policy`. Some organisations only let their people use apps from a verified publisher; that needs a Microsoft partner account, so it can wait. Their people can use another way to sign in.
7. From **Overview**, copy the **Application (client) ID**.

Railway variables: `MICROSOFT_CLIENT_ID` (step 7) and `MICROSOFT_CLIENT_SECRET` (step 5).

### LinkedIn (once)

1. At https://www.linkedin.com/developers/apps press **Create app**. LinkedIn insists on linking the app to a LinkedIn Page: pick one you run, or make a page for Richard’s Health. Add the privacy policy link and a logo, then have the page's admin (you) approve the link from the **Settings** tab.
2. **Products**: request **Sign In with LinkedIn using OpenID Connect**. It's granted straight away.
3. **Auth**: under **Authorized redirect URLs for your app** add `https://richardshealth.ai/api/auth/linkedin/callback` and `http://localhost:8000/api/auth/linkedin/callback`. Copy the **Client ID** and **Primary Client Secret** from the same tab.

Railway variables: `LINKEDIN_CLIENT_ID` and `LINKEDIN_CLIENT_SECRET`. The site asks LinkedIn only for `openid` and `email`, not your profile.

### Facebook (once)

1. At https://developers.facebook.com/apps press **Create app**. Use case: **Authenticate and request data from users with Facebook Login**. Name `Richard’s Health`, your email as the contact. No business portfolio is needed.
2. **Use cases → Facebook Login → Customise → Permissions**: add `email` (`public_profile` is there already). Neither needs App Review.
3. **Facebook Login → Settings**: under **Valid OAuth Redirect URIs** add `https://richardshealth.ai/api/auth/facebook/callback`. Leave **Use Strict Mode for redirect URIs** and **Enforce HTTPS** on. Facebook allows `localhost` by itself while the app is in development, so this Mac needs nothing adding.
4. **App settings → Basic**: app domain `richardshealth.ai`, privacy policy `https://richardshealth.ai/privacy-policy`, terms `https://richardshealth.ai/terms-of-use`, **User data deletion** as instructions at `https://richardshealth.ai/privacy-policy` (phase 7's privacy policy says how to delete an account), a category and an app icon. Copy the **App ID** and **App secret** (press **Show**).
5. **App settings → Advanced**: turn on **Require app secret**. The site sends the proof with every request, so this only stops others using the app's tokens.
6. While the app is in **Development** mode only people with a role on it (you, and anyone you add under **App roles → Roles** as a tester) can sign in with Facebook. At launch (phase 7), switch it to **Live**.

Railway variables: `FACEBOOK_CLIENT_ID` (the App ID) and `FACEBOOK_CLIENT_SECRET` (the App secret).

The site uses version 27.0 of Facebook's API (`GRAPH` in `app/oauth.py`). Meta keeps each version for about two years and emails an app's admins before retiring one; moving to a newer one is that one line.

### After adding the variables

https://richardshealth.ai/api/health shows `"set"` beside `microsoft`, `linkedin` and `facebook`, and the Comments page shows their buttons. To try them on this Mac, add the same pairs to `site-app/.env.local` and restart `dev.sh`:

```bash
export MICROSOFT_CLIENT_ID="…"
export MICROSOFT_CLIENT_SECRET="…"
export LINKEDIN_CLIENT_ID="…"
export LINKEDIN_CLIENT_SECRET="…"
export FACEBOOK_CLIENT_ID="…"
export FACEBOOK_CLIENT_SECRET="…"
```

Confirmation emails are printed in the `dev.sh` tab, like sign-in links.
