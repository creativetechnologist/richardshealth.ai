#!/bin/sh
# How Railway starts the site app: bring the database up to date, then serve.
set -e
alembic upgrade head
# "::" listens on IPv6 and IPv4, which Railway's private network needs so Caddy can reach the app.
exec uvicorn app.main:app --host :: --port "${PORT:-8080}" --proxy-headers --forwarded-allow-ips "*"
