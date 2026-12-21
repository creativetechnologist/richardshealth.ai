#!/usr/bin/env python3
"""Local preview server for Richard's Health.

Run:  python3 tools/serve.py        then open  http://localhost:8000/

Pages have the same addresses as on the hosted site: / is the dashboard (preview.html), /contact is contact.html,
and so on. The page files are rebuilt (build_pages.py) whenever public/index.html or tools/page-shell.html changes,
and whenever the figures the preview page shows change (it sends them to /__figures, kept in tools/page-figures.json).

Serves public/, as the hosted site does, with the repo's data/ at /data/. A request for data/<id>.<ext> is answered
from the live copies on this Mac where they exist, so the preview always shows the latest data the daily refresh has
made:
  wearables, freshness and medicines   ../HealthAutoExport_20261114232644/HealthSync/dashboard_export/
  NHS test results                     ../NHS record/nhs_results.csv
  masthead photos                      ../My Photos/mast_photos.csv
Anything else, and everything when those folders aren't there (on another computer), comes from the repo's data/.
Only this computer can reach the server (it listens on 127.0.0.1).

/api/* goes to the site app (site-app/, started with site-app/dev.sh) on port 8001, as Caddy does on the hosted
site. When the site app isn't running, /api/* answers 503 and the rest of the preview works as before. An address
with no file is first offered to the site app's redirects and short links (/admin/redirects), as on the hosted site.
"""
import http.client
import http.server
import json
import os
import sys

import build_pages
from build_pages import BASE, DATA, PUBLIC  # BASE is the Richies Health Data folder, next to the repo

EXPORT = os.path.join(BASE, "HealthAutoExport_20261114232644", "HealthSync", "dashboard_export")
LIVE = {
    **{f"{n}.csv": os.path.join(EXPORT, f"{n}.csv") for n in
       ["withings", "activity", "heart", "sleep", "workouts", "home_bp", "freshness", "med_list", "med_orders", "med_photos"]},
    "nhs_results.csv": os.path.join(BASE, "NHS record", "nhs_results.csv"),
    "mast_photos.csv": os.path.join(BASE, "My Photos", "mast_photos.csv"),
}
PORT = int(sys.argv[1]) if len(sys.argv) > 1 else 8000
SITE_APP = ("127.0.0.1", int(os.environ.get("SITE_APP_PORT", "8001")))
# what passes between the browser and the site app, each way
TO_APP = ("Accept", "Content-Type", "Cookie", "Origin", "Referer", "User-Agent", "X-Requested-With")
FROM_APP = ("content-type", "set-cookie", "location", "retry-after")


class Handler(http.server.SimpleHTTPRequestHandler):
    def __init__(self, *a, **kw):
        super().__init__(*a, directory=PUBLIC, **kw)

    def is_api(self):
        return self.path == "/api" or self.path.startswith(("/api/", "/api?"))

    def proxy_to_site_app(self):
        size = int(self.headers.get("Content-Length") or 0)
        body = self.rfile.read(size) if size else None
        headers = {h: self.headers[h] for h in TO_APP if self.headers.get(h)}
        headers.update({"Host": self.headers.get("Host", f"localhost:{PORT}"),
                        "X-Forwarded-For": self.client_address[0], "X-Forwarded-Proto": "http",
                        "X-Client-IP": self.client_address[0]})
        conn = http.client.HTTPConnection(*SITE_APP, timeout=30)
        try:
            conn.request(self.command, self.path, body=body, headers=headers)
            resp = conn.getresponse()
            status, reason, data = resp.status, resp.reason, resp.read()
            out = [(k, v) for k, v in resp.getheaders() if k.lower() in FROM_APP]
        except OSError:
            status, reason = 503, "Site app not running"
            data = json.dumps({"ok": False, "error": "The site app isn't running on this Mac: start it with site-app/dev.sh"}).encode()
            out = [("Content-Type", "application/json")]
        finally:
            conn.close()
        self.send_response(status, reason)
        for k, v in out:
            self.send_header(k, v)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(data)

    do_PUT = do_PATCH = do_DELETE = proxy_to_site_app

    def do_HEAD(self):
        if self.is_api():
            return self.proxy_to_site_app()
        super().do_HEAD()

    def translate_path(self, path):
        clean = path.split("?", 1)[0].split("#", 1)[0]
        if clean.startswith("/data/"):
            name = os.path.basename(clean)
            local = os.path.join(DATA, name)
            if name in LIVE and os.path.exists(LIVE[name]):
                return LIVE[name]
            return local
        if clean == "/":
            clean = "/preview.html"
        if clean.startswith("/comments/"):
            clean = "/comments"  # /comments/<board>/<topic> and so on load the comments page, as in the Caddyfile
        if clean.startswith("/admin/"):
            clean = "/admin"  # /admin/<section> loads the admin page, as in the Caddyfile
        page = os.path.join(PUBLIC, clean.lstrip("/") + ".html")
        if "." not in os.path.basename(clean) and os.path.exists(page):
            return page  # /contact -> contact.html, as Caddy's try_files does
        return super().translate_path(clean)

    def redirect_from_site_app(self):
        """An address with no file: ask the site app for a redirect or short link first, as the Caddyfile does
        (19 Dec 2026). True when it answered with one; otherwise the 404 goes ahead as before."""
        conn = http.client.HTTPConnection(*SITE_APP, timeout=10)
        try:
            conn.request("GET", "/api/redirect" + self.path, headers={"User-Agent": self.headers.get("User-Agent", "")})
            resp = conn.getresponse()
            resp.read()
            if resp.status not in (301, 302):
                return False
            self.send_response(resp.status)
            self.send_header("Location", resp.getheader("Location"))
            self.send_header("Cache-Control", resp.getheader("Cache-Control") or "no-cache")
            self.send_header("Content-Length", "0")
            self.end_headers()
            return True
        except OSError:
            return False
        finally:
            conn.close()

    def do_GET(self):
        if self.is_api():
            return self.proxy_to_site_app()
        if not os.path.exists(self.translate_path(self.path)) and self.redirect_from_site_app():
            return
        clean = self.path.split("?", 1)[0]
        if clean.endswith((".html", "/")) or "." not in os.path.basename(clean):
            try:
                build_pages.build_if_stale()
            except Exception as err:  # serve the last good pages rather than nothing
                sys.stderr.write(f"build_pages.py failed: {err}\n")
        super().do_GET()

    def do_POST(self):
        """The preview page sends the figures it drew (see page-shell.html); keep them for build_pages.py."""
        if self.is_api():
            return self.proxy_to_site_app()
        if self.path != "/__figures":
            self.send_error(404)
            return
        try:
            size = int(self.headers.get("Content-Length", 0))
            if size > 2_000_000:
                raise ValueError("too large")
            new = json.loads(self.rfile.read(size))
            if not isinstance(new, dict) or not all(isinstance(k, str) and isinstance(v, str) for k, v in new.items()):
                raise ValueError("expected {key: text}")
        except ValueError as err:
            self.send_error(400, str(err))
            return
        changed = build_pages.save_figures(new)
        self.send_response(204)
        self.end_headers()
        if changed:
            build_pages.build_if_stale()

    def end_headers(self):
        self.send_header("Cache-Control", "no-store")
        super().end_headers()

    def log_message(self, fmt, *args):
        if args and str(args[1])[0] in "45":
            sys.stderr.write("%s\n" % (fmt % args))


if __name__ == "__main__":
    missing = [n for n, p in LIVE.items() if not os.path.exists(p) and not os.path.exists(os.path.join(DATA, n))]
    if missing:
        print("Not found (those sections will show 'Failed to load'):", ", ".join(missing))
    build_pages.build()
    print(f"Richard's Health local preview: http://localhost:{PORT}/  (Ctrl+C to stop)")
    http.server.ThreadingHTTPServer(("127.0.0.1", PORT), Handler).serve_forever()
