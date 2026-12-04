#!/bin/sh
# Run the site app on this Mac, for the local preview (serve.py passes /api/* to it).
# Needs Postgres.app running. First time: see "Running it on this Mac" in README.md.
set -e
cd "$(dirname "$0")"
.venv/bin/alembic upgrade head
exec .venv/bin/uvicorn app.main:app --host 127.0.0.1 --port "${PORT:-8001}" --reload
