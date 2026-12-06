# Richard's Health: dashboard code

TODO
====

1.5 Add a header with Instagram link, github link and sign in and out + anything else which is cool such as some latest stats on my health and update status
1.6 Licences open source etc
1.7 Link to GitHub
1.75 Daily and weekly email updates - perhaps allow the user to type in the sort of info they want to see and let AI gnerate a personalised message
1.8 Show normal blood sugar levels like 5 etc
1.85 Before and after pics
1.9 Add audit history
1.92 imporove email branding
2. Put in influencers Dr Boodhooa and Jamie
3. Improve Forum
4. Put in marketing connections
5. Automate Social Media
6. Click on a health item and comment about that specifically. 

Where the data comes from:

- Wearables, data status and medicines: read live from `HealthSync/dashboard_export/`, so the preview shows whatever the daily refresh last made.
- NHS test results: `NHS record/nhs_results.csv`. Masthead photos: `My Photos/mast_photos.csv`.
- NHS medicines, conditions and events, and the fonts: copies in `data/` here (taken from the dashboard on 26 Nov 2026).
- `data/` also holds a copy of every other file (26 Nov 2026), so the folder runs on any computer with Python 3.
  On another computer those copies are used; on Richard's Mac the live files above take priority.
- The hosted site serves the copies in `data/`. To bring the wearables, data status and medicines up to date,
  run this just before committing (6 Dec 2026), then commit `data/` on its own:
  `python3 ../HealthAutoExport_20261114232644/HealthSync/copy_to_site.py`
  It copies the latest export from the hourly sync, but only after the publishing guard has checked every file:
  if any matches, it copies nothing. The NHS results and masthead photos are still copied by hand.

Pages and addresses (4 Dec 2026):

- Each menu page has its own address: `/` (the health dashboard), `/why-i-built-my-health-dashboard`, `/how-it-was-built-with-claude`, `/about-richard-smith`, `/make-your-own-health-dashboard` and `/contact`. The footer pages are `/privacy-policy`, `/cookie-policy`, `/terms-of-use`, `/medical-disclaimer` and `/accessibility-statement`. Old `/#contact` style links still work and move to the new address.
- `index.html` still holds every page's markup, and `page-shell.html` is the page template. `build_pages.py` turns them into `preview.html` and one `.html` file per page, each with its own title, description, canonical link, social preview tags, structured data (schema.org) and a copy of the page's words for crawlers that don't run JavaScript. It also writes `sitemap.xml`, `robots.txt` and `llms.txt`.
- Titles, descriptions and addresses are set in `PAGES` at the top of `build_pages.py`.
- Figures in that crawler copy (weight lost, HbA1c and so on) come from `page-figures.json`. The local preview sends the figures it shows to `serve.py` each time it loads, so opening the preview before a commit keeps them current.
- The picture shown when the site is shared (`brand/richards-health-share.jpg`, 1200 x 630) is made with `python3 build_pages.py --share-image` (needs Google Chrome). Run it again if the masthead photos or headline change.
- `serve.py` rebuilds the pages whenever `index.html`, `page-shell.html` or `build_pages.py` changes. Without it, run `python3 build_pages.py`. Commit the generated files: the hosted site serves them as they are.
- The site app (`site-app/`, 4 Dec 2026) is the server side, for comments, sign-in and the site admin: a Python service with PostgreSQL, run as a second Railway service. Caddy (and `serve.py` locally) passes `/api/*` to it. How to run and deploy it: `site-app/README.md`. The plan: `docs/site-comments-plan.md`. Neither folder is copied into the site's own image (`.dockerignore`).
- Google Analytics (through Google Tag Manager) loads by default. The footer's "Turn off cookies please" button (and the one on the Cookie policy page) turns it off or back on; the choice is kept in the browser's local storage as `hd-analytics-consent`, and a Global Privacy Control signal counts as off. If the cookies or the Tag Manager setup change, update the Cookie policy page too.
