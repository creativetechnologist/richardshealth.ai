FROM caddy:2.10-alpine
COPY . /srv
COPY Caddyfile /etc/caddy/Caddyfile
