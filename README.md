# Richard's Health: dashboard code

A copy of the dashboard's page code, exported on 26 Nov 2026 (index.html at version 106).
Live site: https://claude.ai/artifact/ErgB1Pw5WNKKPSop4McJpe

## How it fits together

- `index.html` is the page markup. It loads the CSS files at the top and the JS files at the bottom, in this order:
  charts.js, calcs.js, app.js, bloods.js, meds.js, status.js, mast.js, pages.js, share.js, site.js.
- `charts.js` holds the d3 chart helpers (`window.HD`). `calcs.js` holds the calculations shown in Sources.
- Each section has its own file: `bloods.*` (blood tests), `meds.*` (medications), `status.*` (data status),
  `mast.*` (masthead photos), `site.*` and `pages.js` (the extra pages and menu), `share.*` (share buttons).
- `style.css` is the base; `polish.css` and the section CSS files override it.

## Running it locally

1. Open Terminal and run:
   `cd ~/Documents/"Richies Health Data"/dashboard-code && python3 serve.py`
2. Open http://localhost:8000/preview.html (add `?dark` to the address for the dark theme).
3. Edit and save a file, then reload the page. Ctrl+C in Terminal stops the server.

Where the data comes from:

- Wearables, data status and medicines: read live from `HealthSync/dashboard_export/`, so the preview shows whatever the daily refresh last made.
- NHS test results: `NHS record/nhs_results.csv`. Masthead photos: `My Photos/mast_photos.csv`.
- NHS medicines, conditions and events, and the fonts: copies in `data/` here (taken from the dashboard on 26 Nov 2026).
- `data/` also holds a copy of every other file (26 Nov 2026), so the folder runs on any computer with Python 3.
  On another computer those copies are used; on Richard's Mac the live files above take priority.

The local files (`preview.html`, `serve.py`, `local/dash.js`, `local/lib/d3.min.js`) are a stand-in for the dashboard
and are never uploaded. They approximate the live page: the Sources panel, comments and exact theme colours are
not there, so always check the live site after an upload. Errors from the page code show in the browser's
developer console (View > Developer > JavaScript Console in Chrome).

`data/` holds parts of your NHS record, so keep this folder private.

## Editing

1. Edit the files here in VS Code. Saving does not change the live site.
2. Ask Claude to upload your changes. Only changed files are sent, and the page is checked after.
3. Avoid asking Claude to change the same file on claude.ai while you are editing it here, or one change will overwrite the other.
4. Never add excluded medicine names to the code (see the publishing guardrail).
