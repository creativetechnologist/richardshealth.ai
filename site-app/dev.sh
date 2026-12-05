#!/bin/sh
# Run the site app on this Mac, for the local preview (serve.py passes /api/* to it).
# Needs Postgres.app running. First time: see "Running it on this Mac" in README.md.
set -e
cd "$(dirname "$0")"
# This Mac: sign-in emails are printed here instead of sent, the site is at http://localhost:8000, and the
# publishing exclusion terms come straight from the file the daily refresh uses.
export SITE_APP_DEV=1
# Google sign-in and the admin on this Mac (optional): site-app/.env.local, never committed, with lines such as
#   export GOOGLE_CLIENT_ID=...  export GOOGLE_CLIENT_SECRET=...  export ADMIN_EMAIL=...
if [ -f .env.local ]; then . ./.env.local; fi
export SITE_ORIGIN="${SITE_ORIGIN:-http://localhost:8000}"
export PUBLISH_EXCLUSIONS_FILE="${PUBLISH_EXCLUSIONS_FILE:-$(cd ../.. && pwd)/HealthAutoExport_20261114232644/Medicines/publish_exclusions.txt}"
.venv/bin/alembic upgrade head
exec .venv/bin/uvicorn app.main:app --host 127.0.0.1 --port "${PORT:-8001}" --reload
