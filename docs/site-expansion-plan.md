# Site expansion: launch fixes, follow strip, press page and the dashboard's own pages

Agreed with Richard on 15 December 2026 (the questions and his answers are in the Google Doc "Richard's Health site
plan and questions, December 2026"). Built on 18 December 2026. This file says what was built and what's left, for
whoever works on the site next.

## Rules that apply to every change

- **Publishing guard.** Every new piece of copy, caption, file name and post goes through
  `HealthSync/publish_guard.py` before it goes anywhere. `build_pages.py` runs it on every page it writes.
- **Medicines stay plain fact.** No link from a prescription medicine to anywhere but nhs.uk, and no price or order
  button on one. `export_medicines.py` enforces it and logs a `LINK` line when it drops something. Posts never name
  Mounjaro.
- **No remission claim.** Remission of type 2 diabetes needs an HbA1c under 48 mmol/mol at least 3 months after the
  last glucose-lowering medicine, Mounjaro included (2021 international consensus; Diabetes UK). Until then the site
  never says "no longer diabetic", "in remission", "reversed" or "off diabetes medicines".
- **Commit each change when it's done.** The hourly push (`HealthSync/push_site_data.sh`, :05 past each hour) only
  bakes the pages when the site's code has no uncommitted changes.

## Done (18 December 2026)

1. **Superdrug link removed** from the Mounjaro note in `Medicines/medicines.csv`.
2. **Remission wording.** Headline (Option C, figures live): "At my heaviest, in May 2024, I weighed 143.8 kg and had
   type 2 diabetes. Now I'm 89.8 kg, off the diabetes tablets, and every number is public." The headline figure is
   "Glucose-lowering medicines" and counts Mounjaro; Mounjaro is on the HbA1c chart's medicine timeline from May 2026
   and in "Medicines taken now". The remission note gives no date while a glucose-lowering medicine is still taken.
   Share text, share buttons, share image, search descriptions, the newsletter pop-up, llms.txt and the README match.
   - `medicines.csv` has four new columns: `lowers_glucose` (yes for a glucose-lowering medicine that isn't in the
     NHS record), `started` and `stopped` (2026-05 or 2026-05-14), and `status_note` (a few words, e.g. "dose being
     reduced"). `photo = none` shows no photo. When Richard puts the month of his last Mounjaro dose in `stopped`,
     the remission test date appears by itself (`HD.glucoseMeds` in calcs.js, metric `diabetes_meds`).
3. **Follow strip** under the headline figures and under the previous and next buttons on every dashboard page:
   Instagram and X large; TikTok, YouTube, Threads and Bluesky small (all @richards_health except X @richardshealth
   and Bluesky @richardshealth.ai). Each click pushes a `follow_click` event to Tag Manager.
4. **UTM tags.** `tools/utm.py` builds every tagged link and refuses unknown sources or mediums. Readers' share
   buttons use `utm_medium=share`. The admin's Visitors section has a Campaigns table (one line per
   `utm_campaign` and `utm_content`).
5. **Search Console and Bing** were verified by Richard under richard@richardshealth.ai. Sitemap resubmitted after the
   split.
6. **/press**: story in 150 words, live key figures, "getting it right" box, six photos plus logo and share image
   (EXIF stripped, credited to Richard Smith, in the structured data), a zip of them all, four quotes, fast facts,
   contact. The mobile number shows as text on that page only: never in the structured data or llms files
   (`data-llms-skip`). Linked from the footer and Contact, not the menu.
7. **Bluesky** @richardshealth.ai is on the site (top bar, About, Contact, follow strip, structured data).
8. **The dashboard on its own pages.** Overview at `/`, then `/weight-and-body-composition`,
   `/hba1c-blood-sugar-diabetes-medicines`, `/blood-pressure-and-cholesterol`, `/blood-test-results`,
   `/steps-walking-and-workouts`, `/sleep-and-resting-heart-rate`, `/conditions-and-care`,
   `/medicines-and-supplements`, `/weight-loss-timeline`, and `/data-sources` outside the order. Each page is a
   `div.hd-page[data-dash-page]` in index.html with a breadcrumb, an h1 and a plain-words introduction, previous and
   next buttons (top and foot, "n of 10", the arrow keys follow them), and its own title, description, breadcrumb
   and Dataset in `PAGES`. Old `/#section` links open the right page (pages.js); a link to something within a page
   keeps its anchor. Charts redraw at their real width when a page shows.

## Still to do

- **Google Analytics**: switch on "page changes based on browser history events" so each dashboard page counts (Richard,
  in GA). Since 18 Dec `pages.js` sets each page's title before the address changes, so those page views carry the
  right title. Add a GA4 event tag in Tag Manager for `follow_click`.
- **Search Console**: request indexing for the home page, /why-i-built-my-health-dashboard,
  /how-it-was-built-with-claude and /press. Optional: IndexNow for Bing.
- **Link previews**: refresh LinkedIn's Post Inspector and post a test on X so old cards with the old headline go.
- **Bios** on Instagram, X, TikTok, YouTube, Threads and Bluesky: check none says "no longer diabetic"; profile links
  use `utm_medium=bio`.
- **Buffer**: turn off its link tracking and shortening.
- Later: a share image for each dashboard page; cornerstone pages ("HbA1c from 61 to 31", "Sleep and weight loss")
  linked both ways with their dashboard pages; weekly /updates pages with their own menu item.

## Done on 19 December 2026

- **Redirects and short links** in the admin at `/admin/redirects` (`site-app/app/redirects.py`, migration 0011).
  - Short links for posts: `richardshealth.ai/go/<name>` lands on its page with the post's UTM tags added (source and
    medium from the same lists as `tools/utm.py`). Temporary (302) by default, so a link can be repointed later.
  - Redirects: an old address to any page of the site or another site, permanent (301) by default, temporary as an
    option. The visitor's own query is passed on; a short link's own tags win.
  - How it works: Caddy asks the site app (`/api/redirect/<address>`) before it shows the 404 page, so a redirect only
    ever answers an address that isn't a page. If the site app is down, unknown addresses answer 502 until it's back.
  - Refused: the home page, `/api`, `/admin`, `/comments`, a second redirect for the same address, and loops (followed
    through other redirects, up to 10 hops).
  - Each use is counted by day (people and bots apart) in `redirect_uses`, kept out of the audit trail like `visits`.
    Every change is in the admin log and the audit trail. `serve.py` asks the site app the same way on the Mac.
- **Medicines page**: the button on each medicine is now "View product on <shop>" instead of "Buy again".

## Done later on 18 December 2026

- **Since your last visit.** A returning visitor sees a line at the top of the masthead notes: new weigh-ins (weight
  then and now), new blood and urine test results, and more days of sleep and heart rate since their last visit on an
  earlier day, each linking to its page (`since-visit` in app.js, `HD.sinceVisit` for the logic, `.hd-since` in
  mast.css). One item in local storage, `hd-last-visit`, never sent anywhere; listed in the Cookie policy. Nothing on a
  first visit or in the bake (`?hd-prerender=1`).

## On hold

The newsletter: the Sunday email (site app `digest.py`, a Postmark broadcast stream) and the pop-up change to "the
week's numbers every Sunday". Until the email exists, the pop-up only promises "every week".
