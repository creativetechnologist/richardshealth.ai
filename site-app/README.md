# Site app

The server side of richardshealth.ai: comments, sign-in and the data behind the site admin at /admin. Plan: [docs/site-comments-plan.md](../docs/site-comments-plan.md).

Python (FastAPI), with PostgreSQL. Caddy passes `/api/*` on the site to this app; everything else is still the static site.

- `app/main.py`: the web addresses (so far only `/api/health`).
- `app/models.py`: the database tables. `migrations/versions/`: the changes that create them.
- `tests/`: run against their own database, `richardshealth_test`.

## Running it on this Mac

Needs Postgres.app running. First time only, from `site-app/`:

```bash
python3 -m venv .venv && .venv/bin/pip install -r requirements-dev.txt
```

```bash
createdb -h localhost richardshealth_dev && createdb -h localhost richardshealth_test
```

Then, each time, in its own terminal tab (from `dashboard-code/`):

```bash
sh site-app/dev.sh
```

It brings the database up to date and runs on port 8001, restarting when the code changes. `python3 serve.py` passes `/api/*` to it, so the local preview at http://localhost:8000/ works as the live site does. Without it, `/api/*` answers 503 and the rest of the preview is unaffected.

Tests, from `site-app/`:

```bash
.venv/bin/pytest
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
