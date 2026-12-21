FROM caddy:2.10-alpine
# The hosted site (21 Dec 2026): public/ is served as it is, with the open data from data/ at /data/.
# Nothing else in the repo goes into the image, so nothing else can be served by mistake.
COPY public/ /srv/
COPY data/ /srv/data/
COPY Caddyfile /etc/caddy/Caddyfile
