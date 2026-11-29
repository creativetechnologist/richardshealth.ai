#!/usr/bin/env python3
"""Local preview server for Richard's Health.

Run:  python3 serve.py        then open  http://localhost:8000/preview.html

Serves this folder. A request for data/<id>.<ext> is answered from the live copies on this Mac where they
exist, so the preview always shows the latest data the daily refresh has made:
  wearables, freshness and medicines   ../HealthAutoExport_20261114232644/HealthSync/dashboard_export/
  NHS test results                     ../NHS record/nhs_results.csv
  masthead photos                      ../My Photos/mast_photos.csv
Anything else, and everything when those folders aren't there (on another computer), comes from data/ here.
Only this computer can reach the server (it listens on 127.0.0.1).
"""
import http.server
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
BASE = os.path.dirname(HERE)  # the Richies Health Data folder
EXPORT = os.path.join(BASE, "HealthAutoExport_20261114232644", "HealthSync", "dashboard_export")
LIVE = {
    **{f"{n}.csv": os.path.join(EXPORT, f"{n}.csv") for n in
       ["withings", "activity", "heart", "sleep", "workouts", "home_bp", "freshness", "med_list", "med_orders", "med_photos"]},
    "nhs_results.csv": os.path.join(BASE, "NHS record", "nhs_results.csv"),
    "mast_photos.csv": os.path.join(BASE, "My Photos", "mast_photos.csv"),
}
PORT = int(sys.argv[1]) if len(sys.argv) > 1 else 8000


class Handler(http.server.SimpleHTTPRequestHandler):
    def __init__(self, *a, **kw):
        super().__init__(*a, directory=HERE, **kw)

    def translate_path(self, path):
        clean = path.split("?", 1)[0].split("#", 1)[0]
        if clean.startswith("/data/"):
            name = os.path.basename(clean)
            local = os.path.join(HERE, "data", name)
            if name in LIVE and os.path.exists(LIVE[name]):
                return LIVE[name]
            return local
        return super().translate_path(path)

    def end_headers(self):
        self.send_header("Cache-Control", "no-store")
        super().end_headers()

    def log_message(self, fmt, *args):
        if args and str(args[1])[0] in "45":
            sys.stderr.write("%s\n" % (fmt % args))


if __name__ == "__main__":
    missing = [n for n, p in LIVE.items() if not os.path.exists(p) and not os.path.exists(os.path.join(HERE, "data", n))]
    if missing:
        print("Not found (those sections will show 'Failed to load'):", ", ".join(missing))
    print(f"Richard's Health local preview: http://localhost:{PORT}/preview.html  (Ctrl+C to stop)")
    http.server.ThreadingHTTPServer(("127.0.0.1", PORT), Handler).serve_forever()
