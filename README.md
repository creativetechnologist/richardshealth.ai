<img width="1200" height="630" alt="Richard's Health: at my heaviest, in May 2024, I weighed 143.8 kg and had type 2 diabetes. Now I'm off the diabetes tablets, and every number is public." src="public/brand/richards-health-share.jpg" />

# Richard's Health: dashboard code

<img width="160" align="right" height="160" alt="Richard Smith" src="https://github.com/user-attachments/assets/f050d69a-3da3-46b1-83f4-b6da46e70fbe" />

The code behind [richardshealth.ai](https://richardshealth.ai): a public health dashboard built from three years of Richard Smith's own data. Wearables, NHS test results, medicines and photos, all in one place.

> At my heaviest, in May 2024, I weighed 143.8 kg and had type 2 diabetes. Now I'm off the diabetes tablets, and **every number is public**.

[![DOI](https://zenodo.org/badge/DOI/10.5281/zenodo.25457762.svg)](https://doi.org/10.5281/zenodo.25457762)

## The data

The health data in [`data/`](data/) is free to use under CC BY 4.0, refreshed every day. A citable snapshot is on Zenodo, and the same files are on Kaggle with a starter notebook. Every copy is listed at [richardshealth.ai/open-data](https://richardshealth.ai/open-data).

To cite it: Smith, R. (2026). *Richard's Health: 5 years of personal health data (weight, steps, sleep and NHS blood tests)* (Version 2026-12-20) [Data set]. Zenodo. https://doi.org/10.5281/zenodo.25457762

## What it does

- **Shows the numbers.** Weight, HbA1c, blood pressure, sleep, heart, activity and workouts, drawn from wearables and the NHS record, refreshed by the hourly sync.
- **Tells the story.** Pages on why it was built, how it was built with Claude, and how to make your own.
- **Lets people talk back.** Comments, a forum and sign-in, run by the site app.
- **Arrives whole.** Every page is baked with its figures, tables and charts already drawn, so it shows at once, and link previews, AI crawlers and plain-text readers see every table (8 Dec 2026).
- **Plays nicely with search and AI assistants.** Every page gets its own address, title, social preview and structured data, with true publish and change dates. The dashboard's data is described as a Dataset for Google Dataset Search, and `llms.txt` and `llms-full.txt` give AI assistants the key figures and every page's words.

## To do

The launch-week work and the dashboard's own pages (built 18 Dec 2026, with what's left): [docs/site-expansion-plan.md](docs/site-expansion-plan.md).

### Site

- [ ] Before and after pictures
- [ ] Add an audit history
- [ ] Click on a health item and comment on that item specifically
- [ ] New feature request which can be made but does require the user to be logged in
- [ ] Increase GEO and SEO optimisation and get stats about this in the dashboard (the on-site work was done on 8 Dec 2026; still to do:)
  - [x] Verify the site in Google Search Console and Bing Webmaster Tools, and submit `sitemap.xml` to both (Bing also feeds ChatGPT search, Copilot and DuckDuckGo)
  - [ ] Point `www.richardshealth.ai` at the site (it doesn't resolve yet), so it moves to `richardshealth.ai`
  - [ ] Write a page on how I lost the weight: food, exercise and routine, in my own words. It's what most people search for, and the site doesn't say it yet
  - [ ] Get links from elsewhere: Formulate's site, LinkedIn, the GitHub README, interviews and forums
- [ ] Make a store! 
- [ ] Put GA code in Railway variable

### Email

- [ ] Daily and weekly email updates. Perhaps let the reader type in the sort of thing they want to see, and have AI write them a personalised message
- [ ] Improve the email branding
- [ ] Warm up email

### Community and growth

- [ ] Bring in influencers: Dr Boodhooa and Jamie
- [ ] Improve the forum
- [ ] Put in marketing connections
- [ ] Automate social media

### Done

- [x] Faster loading after a Pingdom test (23 Dec 2026): every style sheet in one file (`css/bundle.css`) and every page script in one (`js/bundle.json`), both made by `tools/build_pages.py`; pictures on pages that aren't showing wait until they are; logos and favicons kept by browsers for a week. About 40 fewer requests per page
- [x] The dashboard on its own pages, the remission wording, a follow strip, UTM tags with a Campaigns table in the admin, and a press kit at /press (18 Dec 2026): see [docs/site-expansion-plan.md](docs/site-expansion-plan.md)
- [x] On-site SEO and GEO (8 Dec 2026): a real favicon, a 404 page, redirects for duplicate addresses, titles under 60 characters, true publish and change dates in the sitemap and structured data, Article, Dataset and topic markup, a photo and profiles for Richard in the structured data, key figures in `llms.txt`, and every page's words in `llms-full.txt`
- [x] Set up X as [@richardshealth](https://x.com/richardshealth), linked from the top bar, About, Contact and footer, credited on Share on X, and in each page's social tags and structured data (8 Dec 2026)
- [x] A slim top bar with Instagram, GitHub, sign in and out, and the latest figures (6 Dec 2026)

## Running it locally

Needs Python 3 and nothing else.

```bash
python3 tools/serve.py
```

Then open [http://localhost:8000/](http://localhost:8000/). Only this computer can reach it (it listens on 127.0.0.1).

- `tools/serve.py` serves `public/` with `data/` at `/data/`, as the hosted site does. It rebuilds the pages (without baking) whenever `public/index.html`, `tools/page-shell.html`, `tools/build_pages.py` or a script or style sheet changes. To bake them, run `python3 tools/build_pages.py` (see below).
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

The hosted site serves the copies in `data/`, not the live files. Since 8 Dec 2026 the wearables, data status and medicines are kept up to date automatically: every hour at :05 a launchd job on Richard's Mac (`io.richardshealth.push-site-data`, via the small `~/Applications/Health Site Push.app`) runs `HealthSync/push_site_data.sh`, which syncs the iPhone exports, rebuilds the export, copies it into `data/` and commits and pushes `data/` on its own. Its log is `HealthSync/site_push_log.txt`. It only commits when the repo is on `main`.

It also bakes the pages with the new data (`python3 tools/build_pages.py`) and commits them with `data/`, but only when the site's own code (`python3 tools/build_pages.py --sources`) has no uncommitted changes, so half-finished work never goes live. Otherwise it pushes `data/` alone and the log says `pages not baked: uncommitted changes in the site's code`. The pages keep their last baked copy until the next run, and in the browser the live page brings them up to date.

To do the same by hand:

1. Run the copy script (6 Dec 2026), just before committing:

   ```bash
   python3 ../HealthAutoExport_20261114232644/HealthSync/copy_to_site.py
   ```

   It copies the latest export from the hourly sync, but only after the publishing guard has checked every file. If any file matches, it copies nothing.
2. Copy the NHS results and masthead photos by hand. The script doesn't do those yet.
3. Commit `data/` on its own.
4. Bake the pages: `python3 tools/build_pages.py` (needs Google Chrome, about 10 seconds).
5. Commit the generated files too (in `public/`, the page files, `sitemap.xml`, `robots.txt`, `llms.txt`, `css/fonts.css`, `fonts/` and `baked/`, and `tools/page-dates.json`, as `python3 tools/build_pages.py --outputs` lists them). The hosted site serves them as they are.

## Pages and addresses

Updated 18 Dec 2026. The dashboard's own pages, in reading order: `/weight-and-body-composition`, `/hba1c-blood-sugar-diabetes-medicines`, `/blood-pressure-and-cholesterol`, `/blood-test-results`, `/steps-walking-and-workouts`, `/sleep-and-resting-heart-rate`, `/conditions-and-care`, `/medicines-and-supplements`, `/weight-loss-timeline`, and `/data-sources`. The press kit is at `/press`, linked from the footer and Contact.

| Menu pages | Footer pages |
|---|---|
| `/` (the dashboard's Overview) | `/privacy-policy` |
| `/why-i-built-my-health-dashboard` | `/cookie-policy` |
| `/how-it-was-built-with-claude` | `/terms-of-use` |
| `/about-richard-smith` | `/medical-disclaimer` |
| `/make-your-own-health-dashboard` | `/accessibility-statement` |
| `/contact` | |

Old `/#contact` and `/#blood-sugar` style links still work and move to the new address.

### How the pages are built

- `public/index.html` holds every page's markup, and `tools/page-shell.html` is the page template.
- `tools/build_pages.py` turns them into `public/preview.html` and one `.html` file per page in `public/`, each with its own title, description, canonical link, social preview tags and structured data (schema.org). It also writes `sitemap.xml`, `robots.txt`, `llms.txt` (the site in brief for AI assistants, with key figures worked out from `data/`), `llms-full.txt` (every page's words as plain text), `404.html` (the page Caddy shows for a missing address) and `public/brand/richard-smith.jpg` (the 2026 masthead photo at an address that stays put, for the structured data).
- Titles, descriptions and addresses are set in `PAGES` at the top of `tools/build_pages.py`. Keep titles under about 60 characters and descriptions under about 160.
- **Dates (8 Dec 2026).** `tools/page-dates.json` keeps when each page was first published and a fingerprint of its markup, title and description. A page's last-changed date (in the sitemap, the structured data and `llms-full.txt`) moves only when that fingerprint does, so search engines can trust it; the dashboard's also moves with its data. Commit it with the pages.
- **Baking (8 Dec 2026).** `python3 tools/build_pages.py` loads every page in headless Google Chrome, from `public/` with the data in `data/` (never the live files), and writes the page as drawn into its file: figures, tables, lists and charts. Pages with charts are drawn twice, at a desktop's size and a phone's, and CSS shows the drawing that fits. The photos become files in `public/baked/`. Each page is checked with the publishing guard before it's written. `python3 tools/build_pages.py --quick` skips the baking and keeps each page's last baked copy. The forum isn't baked, as it's drawn from the site app.
- **Loading.** The baked page shows at once. Meanwhile the page shell loads the live page (`index.html`, every script and every data file, all at the same time), and only when all of it is in does it swap the live page in, drawn in one go before the browser next paints. Charts don't animate in on a baked page, so nothing visibly changes.
- **Typefaces.** `public/css/fonts.css` and `public/fonts/` are made from `data/brand_fonts.json`, so the fonts load with the page.
- **Caching.** Every script, style sheet, font and `index.html` a page links carries a fingerprint of its contents (`/js/app.js?v=...`), and the `Caddyfile` lets browsers keep those for a year. Pages and data are checked with the site on every visit. So after a change to any script or style sheet, rebuild the pages before committing (`tools/serve.py` does it when you open the preview).
- A page that has never been baked gets a plain copy of its words, with figures from `tools/page-figures.json`, which the local preview keeps current.
- The picture shown when the site is shared (`public/brand/richards-health-share.jpg`, 1200 x 630, also the banner at the top of this file) is made with `python3 tools/build_pages.py --share-image` (needs Google Chrome). Run it again if the masthead photos or headline change.

### The site app

`site-app/` (4 Dec 2026) is the server side, for comments, sign-in and the site admin: a Python service with PostgreSQL, run as a second Railway service. Caddy (and `tools/serve.py` locally) passes `/api/*` to it.

- How to run and deploy it: [site-app/README.md](site-app/README.md)
- The plan: [docs/site-comments-plan.md](docs/site-comments-plan.md)
- Neither folder goes into the site's own image: the `Dockerfile` copies only `public/` and `data/`.

### Cookies and analytics

Google Analytics (through Google Tag Manager) loads by default. The footer's **Turn off cookies please** button (and the one on the Cookie policy page) turns it off or back on.

- The choice is kept in the browser's local storage as `hd-analytics-consent`.
- A Global Privacy Control signal counts as off.
- If the cookies or the Tag Manager setup change, update the Cookie policy page too.

## What's in the repo

Tidied on 21 Dec 2026 into the usual layout for a static site with a small server: what visitors get in `public/`, the open data in `data/`, the server in `site-app/`, and the scripts that build and preview it in `tools/`.

```
richardshealth.ai/
├── public/                  The website, served as it is (Caddy's /srv)
│   ├── index.html           Every page's markup, loaded by each page
│   ├── preview.html         The home page, served at / (made by tools/build_pages.py)
│   ├── <page>.html          One file per page, served at /<page> (made by tools/build_pages.py)
│   ├── 404.html, sitemap.xml, robots.txt, llms.txt, llms-full.txt (made by tools/build_pages.py too)
│   ├── admin.html           The site admin at /admin
│   ├── css/                 Style sheets (fonts.css is made by tools/build_pages.py)
│   ├── js/                  Scripts: the dashboard runtime (dash.js), charts, sections, comments, admin
│   │   └── vendor/          d3, with its licence
│   ├── fonts/, baked/       Made by tools/build_pages.py: the typefaces, and the photos from the baked pages
│   ├── brand/               Logos, the share image and Richard's photo
│   ├── press-kit/           The press photos and their zip, for /press
│   └── favicon.ico, favicon.svg, apple-touch-icon.png
├── data/                    The open data (CC BY 4.0), served at /data/
├── site-app/                The server side: comments, sign-in and the admin (its own Railway service)
├── tools/
│   ├── build_pages.py       Builds the pages, sitemap, robots.txt, llms.txt, llms-full.txt, 404.html and share image
│   ├── page-shell.html      The template every page is built from
│   ├── page-dates.json      When each page was first published and last changed (commit it with the pages)
│   ├── page-figures.json    The figures the local preview last showed, for pages not yet baked
│   ├── serve.py             The local preview server
│   └── utm.py               Builds the tagged links for posts, bios, DMs and pitches
├── docs/                    Plans and notes, including online safety and the site expansion
├── Caddyfile, Dockerfile    How the hosted site is served: the image holds only public/ and data/
└── README.md, LICENSE
```

Addresses on the site follow `public/`: `public/js/app.js` is `/js/app.js`, `public/press-kit/` is `/press-kit/`. The pages keep the addresses they've always had.

## About Richard

Richard Smith is CEO and Co-Founder of [Formulate](https://formulatedigital.co.uk), an engineering-led consultancy in Guildford, Surrey. He built this dashboard with Claude to keep himself honest, and to show others what's possible with their own data.

> This site shares one person's health data. It isn't medical advice: see the [medical disclaimer](https://richardshealth.ai/medical-disclaimer).

- **Web:** [richardshealth.ai](https://richardshealth.ai)
- **Instagram:** [@richards_health](https://www.instagram.com/richards_health/)
- **TikTok:** [@richards_health](https://www.tiktok.com/@richards_health)
- **YouTube:** [@richards_health](https://www.youtube.com/@richards_health)
- **Threads:** [@richards_health](https://www.threads.com/@richards_health)
- **Bluesky:** [@richardshealth.ai](https://bsky.app/profile/richardshealth.ai)
- **X:** [@richardshealth](https://x.com/richardshealth)
- **LinkedIn:** [linkedin.com/in/richardsmithtechnologist](https://www.linkedin.com/in/richardsmithtechnologist/)
- **Get in touch:** [richardshealth.ai/contact](https://richardshealth.ai/contact)

Thanks

Richard.
