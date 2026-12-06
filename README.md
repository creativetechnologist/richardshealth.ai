<img width="1200" height="630" alt="Richard's Health: three years ago I weighed 143 kg and my diabetes was out of control. I am no longer diabetic, and I've lost 54 kg (8 stone)." src="brand/richards-health-share.jpg" />

# Richard's Health: dashboard code

<img width="160" align="right" height="160" alt="Richard Smith" src="https://github.com/user-attachments/assets/f050d69a-3da3-46b1-83f4-b6da46e70fbe" />

The code behind [richardshealth.ai](https://richardshealth.ai): a public health dashboard built from three years of Richard Smith's own data. Wearables, NHS test results, medicines and photos, all in one place.

> Three years ago I weighed 143 kg (22 stone) and my diabetes was out of control. I am no longer diabetic, and I've lost **54 kg** (8 stone).

## What it does

- **Shows the numbers.** Weight, HbA1c, blood pressure, sleep, heart, activity and workouts, drawn from wearables and the NHS record, refreshed by the hourly sync.
- **Tells the story.** Pages on why it was built, how it was built with Claude, and how to make your own.
- **Lets people talk back.** Comments, a forum and sign-in, run by the site app.
- **Plays nicely with search.** Every page gets its own address, title, social preview, structured data and a plain copy of its words for crawlers that don't run JavaScript.

## To do

### Site

- [ ] Link to GitHub
- [ ] Before and after pictures
- [ ] Add an audit history
- [ ] Click on a health item and comment on that item specifically
- [ ] Page about RailWay
- [ ] New feature request which can be made but does require the user to be logged in
- [ ] Increase GEO and SEO optimisation and get stats about this in the dashboard
- [ ] Make a store! 

### Email

- [ ] Daily and weekly email updates. Perhaps let the reader type in the sort of thing they want to see, and have AI write them a personalised message
- [ ] Improve the email branding

### Community and growth

- [ ] Bring in influencers: Dr Boodhooa and Jamie
- [ ] Improve the forum
- [ ] Put in marketing connections
- [ ] Automate social media

### Done

- [x] Open source licences: MIT for the code, CC BY-NC 4.0 for the writing and charts, CC BY 4.0 for the health data, on a new `/licences` page linked from the footer (6 Dec 2026)
- [x] Everywhere an HbA1c is quoted, the average blood sugar it works out to in mmol/L beside it (6 Dec 2026)
- [x] A slim top bar with Instagram, GitHub, sign in and out, and the latest figures (6 Dec 2026)

## Running it locally

Needs Python 3 and nothing else.

```bash
python3 serve.py
```

Then open [http://localhost:8000/](http://localhost:8000/). Only this computer can reach it (it listens on 127.0.0.1).

- `serve.py` rebuilds the pages whenever `index.html`, `page-shell.html` or `build_pages.py` changes. Without it, run `python3 build_pages.py`.
- `/api/*` is passed to the site app on port 8001. When that isn't running, `/api/*` answers 503 and the rest of the preview works as normal. How to run the site app: [site-app/README.md](site-app/README.md).

## Where the data comes from

| Data | Where the preview reads it |
|---|---|
| Wearables, data status and medicines | Live from `HealthSync/dashboard_export/`, so the preview shows whatever the daily refresh last made |
| NHS test results | `NHS record/nhs_results.csv` |
| Masthead photos | `My Photos/mast_photos.csv` |
| NHS medicines, conditions and events, and the fonts | Copies in `data/` here (taken from the dashboard on 26 Nov 2026) |

`data/` also holds a copy of every other file (26 Nov 2026), so the folder runs on any computer with Python 3. On another computer those copies are used; on Richard's Mac the live files above take priority.

## Before you commit

The hosted site serves the copies in `data/`, not the live files. To bring the wearables, data status and medicines up to date:

1. Run the copy script (6 Dec 2026), just before committing:

   ```bash
   python3 ../HealthAutoExport_20261114232644/HealthSync/copy_to_site.py
   ```

   It copies the latest export from the hourly sync, but only after the publishing guard has checked every file. If any file matches, it copies nothing.
2. Copy the NHS results and masthead photos by hand. The script doesn't do those yet.
3. Commit `data/` on its own.
4. Open the local preview once, so the figures in `page-figures.json` are current (see below).
5. Commit the generated page files too. The hosted site serves them as they are.

## Pages and addresses

Updated 4 Dec 2026.

| Menu pages | Footer pages |
|---|---|
| `/` (the health dashboard) | `/privacy-policy` |
| `/why-i-built-my-health-dashboard` | `/cookie-policy` |
| `/how-it-was-built-with-claude` | `/terms-of-use` |
| `/technical-setup` (6 Dec 2026) | |
| `/about-richard-smith` | `/medical-disclaimer` |
| `/make-your-own-health-dashboard` | `/accessibility-statement` |
| `/contact` | `/licences` (6 Dec 2026) |

Old `/#contact` style links still work and move to the new address.

### How the pages are built

- `index.html` holds every page's markup, and `page-shell.html` is the page template.
- `build_pages.py` turns them into `preview.html` and one `.html` file per page, each with its own title, description, canonical link, social preview tags, structured data (schema.org) and a copy of the page's words for crawlers. It also writes `sitemap.xml`, `robots.txt` and `llms.txt`.
- Titles, descriptions and addresses are set in `PAGES` at the top of `build_pages.py`.
- Figures in the crawler copy (weight lost, HbA1c and so on) come from `page-figures.json`. The local preview sends the figures it shows to `serve.py` each time it loads, so opening the preview before a commit keeps them current.
- The picture shown when the site is shared (`brand/richards-health-share.jpg`, 1200 x 630, also the banner at the top of this file) is made with `python3 build_pages.py --share-image` (needs Google Chrome). Run it again if the masthead photos or headline change.

### The site app

`site-app/` (4 Dec 2026) is the server side, for comments, sign-in and the site admin: a Python service with PostgreSQL, run as a second Railway service. Caddy (and `serve.py` locally) passes `/api/*` to it.

- How to run and deploy it: [site-app/README.md](site-app/README.md)
- The plan: [docs/site-comments-plan.md](docs/site-comments-plan.md)
- Neither folder is copied into the site's own image (`.dockerignore`).

### Cookies and analytics

Google Analytics (through Google Tag Manager) loads by default. The footer's **Turn off cookies please** button (and the one on the Cookie policy page) turns it off or back on.

- The choice is kept in the browser's local storage as `hd-analytics-consent`.
- A Global Privacy Control signal counts as off.
- If the cookies or the Tag Manager setup change, update the Cookie policy page too.

## What's in the repo

| File or folder | What it is |
|---|---|
| `index.html`, `page-shell.html` | Every page's markup, and the template they're built into |
| `build_pages.py` | Builds the page files, sitemap, robots.txt, llms.txt and the share image |
| `serve.py` | The local preview server |
| `*.js`, `*.css` | The dashboard's charts, sections and styles (`bloods`, `meds`, `mast`, `top`, `share` and friends) |
| `admin.html`, `admin.js`, `admin.css` | The site admin page at `/admin` |
| `data/` | The copies of the data the hosted site serves |
| `brand/` | Logos and the share image |
| `site-app/` | The server side: comments, sign-in and admin |
| `docs/` | Plans and notes, including online safety |
| `Caddyfile`, `Dockerfile` | How the hosted site is served |

## Licences

Updated 6 Dec 2026. The [Licences page](https://richardshealth.ai/licences) on the site has the same details in full.

| What | Licence | What you can do |
|---|---|---|
| The code: HTML, CSS, JavaScript, the forum app (`site-app/`) and the build scripts | [MIT](LICENSE) | Use, change and share it for anything, including commercial work. Keep the copyright notice. |
| My writing, and the charts of my data | [CC BY-NC 4.0](https://creativecommons.org/licenses/by-nc/4.0/) | Share and adapt them with credit, but not commercially. |
| My health data (`data/`) | [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) ([details](data/LICENSE.md)) | Use it for anything, including research and commercial work, with credit. |
| Photos of me, and the Richard's Health name and logo | All rights reserved | Please ask first. |
| Forum posts | Their writers' own | See the [terms of use](https://richardshealth.ai/terms-of-use). |

The code that draws the charts is MIT, so you can use it to chart your own data; a chart showing my data, such as a screenshot, is CC BY-NC. If you build your own site from this code, please give it your own name, logo and photos.

How to credit:

- Writing and charts: "From Richard's Health by Richard Smith, richardshealth.ai, CC BY-NC 4.0"
- Health data: "Health data from Richard's Health by Richard Smith (richardshealth.ai), CC BY 4.0"

Made by others, under their own licences:

- **Fonts:** DM Sans, Fraunces and Poppins (embedded in `data/brand_fonts.json`), by their project authors, under the [SIL Open Font License 1.1](https://openfontlicense.org).
- **Product photos:** the Withings Body Smart (`brand/withings-body-smart.jpg`) and Oura Ring 4 (`brand/oura-ring-4.png`) photos are © Withings and © Oura. They, and the medicine pack photos (`data/med_photos.csv`), aren't covered by the licences above.
- **Social logos:** from [Simple Icons](https://simpleicons.org) (CC0). The logos are trademarks of their owners.
- **Software:** FastAPI, SQLAlchemy, Alembic and pytest (MIT), Uvicorn and httpx2 (BSD-3-Clause), python-multipart, OpenTelemetry and Caddy (Apache 2.0), Psycopg (LGPL-3.0) and d3 (ISC, licence in `local/lib/d3-LICENSE.txt`).

Questions about reuse: [hello@richardshealth.ai](mailto:hello@richardshealth.ai?subject=Licences).

## About Richard

Richard Smith is CEO and Co-Founder of [Formulate](https://formulatedigital.co.uk), an engineering-led consultancy in Guildford, Surrey. He built this dashboard with Claude to keep himself honest, and to show others what's possible with their own data.

> This site shares one person's health data. It isn't medical advice: see the [medical disclaimer](https://richardshealth.ai/medical-disclaimer).

- **Web:** [richardshealth.ai](https://richardshealth.ai)
- **Instagram:** [@richards_health](https://www.instagram.com/richards_health/)
- **LinkedIn:** [linkedin.com/in/richardsmithtechnologist](https://www.linkedin.com/in/richardsmithtechnologist/)
- **Get in touch:** [richardshealth.ai/contact](https://richardshealth.ai/contact)

Thanks

Richard.
