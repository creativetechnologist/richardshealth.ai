#!/usr/bin/env python3
"""Build one file per menu page, so each has its own address, title, description and structured data.

Run:  python3 tools/build_pages.py      (serve.py also runs it whenever public/index.html, tools/page-shell.html or this
                                         file changes)

From tools/page-shell.html and public/index.html it writes, in public/ (the folder the hosted site serves):
  preview.html                      the home page: the health dashboard (Caddy serves it at /)
  <slug>.html                       one per site page (Caddy serves it at /<slug>)
  sitemap.xml, robots.txt, llms.txt for search engines and AI assistants

Each file carries its own page as drawn (8 Dec 2026): run in full, this script loads every page in headless Google
Chrome, from public/ with the data in data/, and bakes what it draws (figures, tables, lists and charts) into
the file. So the page shows whole the moment it arrives, and link previews, AI crawlers and plain-text readers, which
don't run JavaScript, see every table. In the browser the live page quietly takes over once it has loaded.

  python3 tools/build_pages.py            build and bake (needs Google Chrome; about 10 seconds)
  python3 tools/build_pages.py --quick    build without baking: each page keeps the copy it was last baked with
                                    (serve.py builds this way). A page never baked gets a plain copy of its words,
                                    with the figures the local preview last showed (page-figures.json).

It also makes css/fonts.css and fonts/ from data/brand_fonts.json, and adds a fingerprint (?v=...) to the address of
every script, style sheet and font each page links, so browsers can keep them until they change (Caddyfile).
Where the publishing guard is on this Mac (HealthSync/publish_guard.py), every page is checked with it before it is
written: if anything matches, nothing is written.
Commit the generated files: the hosted site (Dockerfile, Caddyfile) serves them as they are.
"""
import base64
import datetime
import hashlib
import html
import http.server
import importlib.util
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import urllib.parse

# Where things are (21 Dec 2026). Every file name below without a folder of its own is in public/, the folder the
# hosted site serves, and its address on the site is the same name: public/js/app.js is /js/app.js.
TOOLS = os.path.dirname(os.path.abspath(__file__))  # tools/: this script, the page shell and the records it keeps
ROOT = os.path.dirname(TOOLS)                       # the repo
PUBLIC = os.path.join(ROOT, "public")               # the site's own files, served as they are (Dockerfile, Caddyfile)
DATA = os.path.join(ROOT, "data")                   # the open data, served at /data/
BASE = os.path.dirname(ROOT)                        # the Richies Health Data folder, with the live files on this Mac
SITE = "https://richardshealth.ai"
SITE_NAME = "Richard’s Health"
SHARE_FILE = "brand/richards-health-share.jpg"  # 1200 x 630, made by: python3 tools/build_pages.py --share-image
SHARE_IMAGE = f"{SITE}/{SHARE_FILE}"
LINKEDIN = "https://www.linkedin.com/in/richardsmithtechnologist"
INSTAGRAM = "https://www.instagram.com/richards_health/"  # the site's own account (6 Dec 2026)
X_HANDLE = "@richardshealth"  # the site's own account on X (8 Dec 2026)
X_PROFILE = "https://x.com/richardshealth"
BLUESKY_HANDLE = "@richardshealth.ai"  # the site's own account on Bluesky, verified by the domain (15 Dec 2026)
BLUESKY = "https://bsky.app/profile/richardshealth.ai"
# TikTok, YouTube and Threads (18 Dec 2026, handles from Richard): in the follow strip and the structured data
TIKTOK = "https://www.tiktok.com/@richards_health"
YOUTUBE = "https://www.youtube.com/@richards_health"
THREADS = "https://www.threads.com/@richards_health"
FORMULATE = "https://www.formulatedigital.co.uk/"
GITHUB = "https://github.com/creativetechnologist"
REPO = f"{GITHUB}/richardshealth.ai"
# A photo of Richard at a fixed address, for search engines and AI assistants to put a face to the name (8 Dec 2026).
# Made from the 2026 masthead photo in data/mast_photos.csv each time the pages are built.
PORTRAIT_FILE = "brand/richard-smith.jpg"
PORTRAIT = f"{SITE}/{PORTRAIT_FILE}"

# What each page is about, as Wikipedia names it, so search engines and AI assistants can tell exactly which
# condition, device or tool a page means (8 Dec 2026). Used in each page's structured data.
WIKI = "https://en.wikipedia.org/wiki/"
TOPICS = {
    "type-2-diabetes": {"@type": "MedicalCondition", "name": "Type 2 diabetes", "sameAs": WIKI + "Type_2_diabetes"},
    "weight-loss": {"@type": "Thing", "name": "Weight loss", "sameAs": WIKI + "Weight_loss"},
    "hba1c": {"@type": "MedicalTest", "name": "HbA1c", "sameAs": WIKI + "Glycated_hemoglobin"},
    "quantified-self": {"@type": "Thing", "name": "Personal health data", "sameAs": WIKI + "Quantified_self"},
    "claude": {"@type": "SoftwareApplication", "name": "Claude", "applicationCategory": "AI assistant",
               "sameAs": WIKI + "Claude_(language_model)"},
    "apple-health": {"@type": "SoftwareApplication", "name": "Apple Health", "operatingSystem": "iOS",
                     "sameAs": WIKI + "Health_(Apple)"},
    "withings": {"@type": "Organization", "name": "Withings", "sameAs": WIKI + "Withings"},
    "oura": {"@type": "Organization", "name": "Oura", "sameAs": WIKI + "Oura_Health"},
    "nhs-app": {"@type": "SoftwareApplication", "name": "NHS App", "sameAs": WIKI + "NHS_App"},
}
ABOUT = {
    "dashboard": ["type-2-diabetes", "weight-loss", "hba1c", "quantified-self"],
    "why": ["quantified-self", "type-2-diabetes", "weight-loss"],
    "how-it-was-built": ["claude", "apple-health", "quantified-self"],
    "technical-setup": ["claude"],
    "make-your-own": ["claude", "apple-health", "nhs-app", "quantified-self"],
    "withings-scale": ["withings", "weight-loss"],
    "oura-ring": ["oura"],
    "nhs-app-and-website": ["nhs-app", "hba1c"],
    "weight-and-body-composition": ["weight-loss", "withings"],
    "hba1c-blood-sugar-diabetes-medicines": ["hba1c", "type-2-diabetes", "nhs-app"],
    "blood-pressure-and-cholesterol": ["nhs-app"],
    "blood-test-results": ["nhs-app"],
    "steps-walking-and-workouts": ["apple-health", "oura"],
    "sleep-and-resting-heart-rate": ["oura"],
    "conditions-and-care": ["type-2-diabetes", "nhs-app"],
    "medicines-and-supplements": ["type-2-diabetes"],
    "weight-loss-timeline": ["weight-loss", "type-2-diabetes"],
    "data-sources": ["quantified-self", "withings", "oura", "apple-health", "nhs-app"],
    "before-and-after": ["weight-loss", "withings"],
    "open-data": ["quantified-self", "type-2-diabetes"],
}

# The health data files (CC BY 4.0, data/LICENSE.md), described for Google Dataset Search and AI assistants
# (8 Dec 2026). Only these go in the dashboard's Dataset; the photos and fonts in data/ aren't under that licence.
DATASET = [
    ("withings.csv", "Weight, BMI, body fat and lean mass from the Withings Scale"),
    ("activity.csv", "Daily steps, walking distance, flights climbed, walking speed and step length"),
    ("workouts.csv", "Every workout: type, duration and distance"),
    ("heart.csv", "Lowest heart rate and breathing rate each day"),
    ("sleep.csv", "Sleep each night: time in bed, awake, deep, REM and light sleep"),
    ("home_bp.csv", "Blood pressure measured at home"),
    ("nhs_results.csv", "Blood and urine test results from the NHS GP record, with their reference ranges"),
]
DATA_CREDIT = "Health data from Richard’s Health by Richard Smith (richardshealth.ai), CC BY 4.0"
CC_BY = "https://creativecommons.org/licenses/by/4.0/"
# Where the data is published outside the site (20 Dec 2026), listed on the Open data page (/open-data)
ZENODO_DOI = "https://doi.org/10.5281/zenodo.25457762"  # the 20 Dec 2026 snapshot; 10.5281/zenodo.25457761 is every version
ZENODO = "https://zenodo.org/records/25457762"
KAGGLE = "https://www.kaggle.com/datasets/richardshealth/richards-health-5-years-of-personal-health-data"

# The menu pages. id is the section id in index.html. Titles stay under about 60 characters and descriptions
# under about 160, so search results show them whole.
PAGES = [
    {
        "id": "dashboard", "path": "/", "file": "preview.html", "type": "WebPage",
        "name": "Health dashboard",
        "title": "Richard’s Health: weight loss and type 2 diabetes, in data",
        "description": "At his heaviest, in May 2024, Richard Smith weighed 143.8 kg and had type 2 diabetes. Now he’s off the diabetes tablets, and every number is public.",
    },
    # The dashboard on its own pages (18 Dec 2026), in reading order: index.html gives each one a breadcrumb and
    # previous and next buttons, and old /#section links open the right page (pages.js). "dash" marks them; "data" is
    # what the page's own Dataset describes (only the CC BY 4.0 files in DATASET).
    {
        "id": "weight-and-body-composition", "path": "/weight-and-body-composition", "type": "WebPage", "dash": True,
        "name": "Weight and body composition",
        "title": "Weight and body composition | Richard’s Health",
        "description": "Every Withings Scale reading since November 2023: Richard Smith’s weight, BMI and body fat, from 143.8 kg at his heaviest in May 2024 to now.",
        "data": {"files": ["withings.csv"], "measures": ["Body weight", "Body mass index", "Body fat percentage", "Lean mass"]},
    },
    {
        "id": "hba1c-blood-sugar-diabetes-medicines", "path": "/hba1c-blood-sugar-diabetes-medicines", "type": "WebPage", "dash": True,
        "name": "HbA1c, blood sugar and diabetes medicines",
        "title": "HbA1c, blood sugar and diabetes medicines | Richard’s Health",
        "description": "Every HbA1c result in Richard Smith’s NHS GP record, with each glucose-lowering medicine he has taken and when it started and stopped.",
        "data": {"files": ["nhs_results.csv"], "measures": ["HbA1c"]},
    },
    {
        "id": "blood-pressure-and-cholesterol", "path": "/blood-pressure-and-cholesterol", "type": "WebPage", "dash": True,
        "name": "Blood pressure and cholesterol",
        "title": "Blood pressure and cholesterol | Richard’s Health",
        "description": "Clinic and home blood pressure, and total, HDL and non-HDL cholesterol, from Richard Smith’s NHS GP record and his own readings at home.",
        "data": {"files": ["home_bp.csv", "nhs_results.csv"], "measures": ["Blood pressure", "Cholesterol"]},
    },
    {
        "id": "blood-test-results", "path": "/blood-test-results", "type": "WebPage", "dash": True,
        "name": "Blood test results",
        "title": "Blood test results | Richard’s Health",
        "description": "Every blood and urine test result in Richard Smith’s NHS GP record, judged against the normal range the lab printed with it.",
        "data": {"files": ["nhs_results.csv"], "measures": ["Blood test results"]},
    },
    {
        "id": "steps-walking-and-workouts", "path": "/steps-walking-and-workouts", "type": "WebPage", "dash": True,
        "name": "Steps, walking and workouts",
        "title": "Steps, walking and workouts | Richard’s Health",
        "description": "Steps, walking distance and workouts from Richard Smith’s iPhone and Oura Ring: daily averages, best days and how they changed as the weight came off.",
        "data": {"files": ["activity.csv", "workouts.csv"], "measures": ["Steps", "Walking distance", "Flights climbed", "Walking speed", "Step length", "Workouts"]},
    },
    {
        "id": "sleep-and-resting-heart-rate", "path": "/sleep-and-resting-heart-rate", "type": "WebPage", "dash": True,
        "name": "Sleep and resting heart rate",
        "title": "Sleep and resting heart rate | Richard’s Health",
        "description": "Sleep, breathing rate and the lowest heart rate of each day from Richard Smith’s Oura Ring, and how they changed as he lost weight.",
        "data": {"files": ["sleep.csv", "heart.csv"], "measures": ["Sleep duration", "Sleep stages", "Resting heart rate", "Breathing rate"]},
    },
    {
        "id": "conditions-and-care", "path": "/conditions-and-care", "type": "WebPage", "dash": True,
        "name": "Conditions and care",
        "title": "Conditions and care | Richard’s Health",
        "description": "Richard Smith’s diagnosed conditions, how each is treated, and the medicines he takes now, from his GP and hospital records in the NHS App.",
    },
    {
        "id": "medicines-and-supplements", "path": "/medicines-and-supplements", "type": "WebPage", "dash": True,
        "name": "Medicines and supplements",
        "title": "Medicines and supplements | Richard’s Health",
        "description": "The medicines and supplements Richard Smith takes, what each is for and where the supplements come from, with every order. Not recommendations.",
    },
    {
        "id": "weight-loss-timeline", "path": "/weight-loss-timeline", "type": "WebPage", "dash": True,
        "name": "Three years, step by step",
        "title": "Three years, step by step | Richard’s Health",
        "description": "Three years of Richard Smith’s weight loss and type 2 diabetes care, step by step: every milestone from the scale, his GP record and his activity data.",
    },
    {
        # outside the previous and next order: linked from the Overview, each page's "data to" line and the menu
        "id": "data-sources", "path": "/data-sources", "type": "WebPage", "dash": True,
        "name": "Data sources",
        "title": "Data sources | Richard’s Health",
        "description": "Where every number on Richard’s Health comes from, how current each source is, and the definitions and caveats behind the figures.",
    },
    {
        "id": "why", "path": "/why-i-built-my-health-dashboard", "type": "Article",
        "name": "Why did I build this site?",
        "title": "Why I built a personal health dashboard | Richard’s Health",
        "description": "My weight, sleep, blood tests and medicines were spread across four apps. Why I put three years of my health data in one place, for anyone to see.",
    },
    {
        "id": "how-it-was-built", "path": "/how-it-was-built-with-claude", "type": "TechArticle",
        "name": "How this was built",
        "title": "How I built a health dashboard with Claude | Richard’s Health",
        "description": "Built with Claude in about a week: Apple Health, a Withings Scale, an Oura Ring and the NHS App feed one dashboard that refreshes itself every day.",
    },
    {
        # 6 Dec 2026: every tool the site is built with and runs on, with links to each and to Formulate
        "id": "technical-setup", "path": "/technical-setup", "type": "TechArticle",
        "name": "Technical setup",
        "title": "Technical setup: Claude, Railway, Python | Richard’s Health",
        "description": "Everything this health site runs on: Claude, VS Code, Git and GitHub, Railway, Docker, Caddy, Python, FastAPI, PostgreSQL and SQLite, and what each does.",
    },
    {
        "id": "about-richard", "path": "/about-richard-smith", "type": "ProfilePage",
        "name": "About Richard Smith",
        "title": "About Richard Smith, CEO of Formulate | Richard’s Health",
        "description": "Richard Smith is CEO and co-founder of Formulate, a technology consultancy in Guildford, Surrey, and the person behind this personal health dashboard.",
    },
    {
        "id": "make-your-own", "path": "/make-your-own-health-dashboard", "type": "HowTo",
        "name": "Make your own health site",
        "title": "Make your own health dashboard with Claude | Richard’s Health",
        "description": "A step-by-step guide to building your own health dashboard from Apple Health and NHS App data with Claude, with starter prompts. No coding needed.",
    },
    {
        # Forum (4 Dec 2026): /comments/<board>, /comments/<board>/<topic>, /comments/search and
        # /comments/account load this same page (Caddyfile, serve.py), and comments.js shows the right part of it.
        "id": "comments", "path": "/comments", "type": "WebPage", "subpaths": True,
        "name": "Forum",
        "title": "Forum: have your say | Richard’s Health",
        "description": "The forum on Richard’s Health: say what you think of the site, ask how it was built, or talk about health with other readers. Anyone can read; sign in to post.",
    },
    {
        "id": "contact", "path": "/contact", "type": "ContactPage",
        "name": "Contact",
        "title": "Contact Richard Smith | Richard’s Health",
        "description": "Get in touch about the Richard’s Health site, how it was built with Claude, Claude training for your team, or a data project for your business.",
    },
    {
        # 18 Dec 2026: the photos in date order with the weight at the time, in the menu
        "id": "before-and-after", "path": "/before-and-after", "type": "WebPage",
        "name": "Before and after",
        "title": "Before and after: photos, 2023 to now | Richard’s Health",
        "description": "Photos of Richard Smith from 2023 to 2026, each with his weight at the time from his Withings Scale, from 143.8 kg at his heaviest to now.",
    },
    {
        # 18 Dec 2026: in the menu (Richard, 18 Dec), and linked from the footer and Contact. Its photos go in the structured data with
        # their credit; the mobile number on it never does (and stays out of llms-full.txt: data-llms-skip).
        "id": "press", "path": "/press", "type": "WebPage",
        "name": "Press kit",
        "title": "Press kit: story, figures and photos | Richard’s Health",
        "description": "Richard Smith’s story in 150 words, the key figures as they stand today, photos to download with credits, quotes, and how to reach him.",
    },
    {
        # 20 Dec 2026: where the data is published outside the site (Zenodo, Kaggle, GitHub), linked from the footer,
        # the press kit and Licences
        "id": "open-data", "path": "/open-data", "type": "WebPage",
        "name": "Open data",
        "title": "Open data: download and cite my health data | Richard’s Health",
        "description": "Where to download Richard Smith’s health data: Zenodo, with a DOI to cite, Kaggle and GitHub, all free under CC BY 4.0, and how to credit it.",
    },
    # where the data comes from (6 Dec 2026): every mention of these on the site links to its page
    {
        "id": "withings-scale", "path": "/withings-scale", "type": "Article",
        "name": "Withings Scale",
        "title": "Withings Scale: weight and body fat data | Richard’s Health",
        "description": "How the Withings Scale at home measures my weight and body fat, how each reading reaches this dashboard, and what to bear in mind when reading the figures.",
    },
    {
        "id": "oura-ring", "path": "/oura-ring", "type": "Article",
        "name": "Oura Ring",
        "title": "Oura Ring: my heart rate and sleep data | Richard’s Health",
        "description": "How the Oura Ring I wear day and night tracks my heart rate, breathing, sleep and steps, how its data reaches this dashboard, and its limits.",
    },
    {
        "id": "nhs-app-and-website", "path": "/nhs-app-and-website", "type": "Article",
        "name": "NHS App and website",
        "title": "The NHS App and website: my GP record | Richard’s Health",
        "description": "How my blood tests, blood pressure, medicines and conditions come from my GP record in the NHS App and on nhs.uk, what is left out, and how to see your own.",
    },
    # footer pages: the small print
    {
        "id": "privacy", "path": "/privacy-policy", "type": "WebPage", "footer": True,
        "name": "Privacy policy",
        "title": "Privacy policy | Richard’s Health",
        "description": "What richardshealth.ai collects about visitors and people who use the forum, why, who it is shared with, and your rights under UK data protection law.",
    },
    {
        "id": "cookies", "path": "/cookie-policy", "type": "WebPage", "footer": True,
        "name": "Cookie policy",
        "title": "Cookie policy | Richard’s Health",
        "description": "The cookies richardshealth.ai uses: one to keep you signed in to the forum, and Google Analytics to count visits. What each does and how long it lasts.",
    },
    {
        "id": "terms", "path": "/terms-of-use", "type": "WebPage", "footer": True,
        "name": "Terms of use",
        "title": "Terms of use | Richard’s Health",
        "description": "The terms for using richardshealth.ai: the rules for the forum, reporting and complaints, sharing the content, accuracy, liability and governing law.",
    },
    {
        "id": "medical-disclaimer", "path": "/medical-disclaimer", "type": "WebPage", "footer": True,
        "name": "Medical disclaimer",
        "title": "Medical disclaimer | Richard’s Health",
        "description": "Richard’s Health is one person’s health record, not medical advice. Talk to your GP before changing any medicine or treatment.",
    },
    {
        "id": "accessibility", "path": "/accessibility-statement", "type": "WebPage", "footer": True,
        "name": "Accessibility statement",
        "title": "Accessibility statement | Richard’s Health",
        "description": "How accessible richardshealth.ai is, what it aims for (WCAG 2.2 AA), known limits, and how to report a problem.",
    },
    {
        "id": "licences", "path": "/licences", "type": "WebPage", "footer": True,
        "name": "Licences",
        "title": "Open source licences | Richard’s Health",
        "description": "What you can reuse from richardshealth.ai and how to credit it: the code is MIT, the writing and charts are CC BY-NC 4.0, and the health data is CC BY 4.0.",
    },
]
for p in PAGES:
    p.setdefault("file", p["path"].strip("/") + ".html")

SHELL = os.path.join(TOOLS, "page-shell.html")
FIGURES = os.path.join(TOOLS, "page-figures.json")
FONTS = os.path.join(DATA, "brand_fonts.json")
FONTS_CSS = "css/fonts.css"  # made from data/brand_fonts.json (make_fonts)
# One style sheet and one file of scripts for every page (23 Dec 2026), made by make_bundles(), so a page asks the site
# for 2 files instead of 27 (Pingdom's "Make fewer HTTP requests"). Edit the separate files, not these.
CSS_BUNDLE = "css/bundle.css"   # fonts.css, then every style sheet index.html links, in its order
JS_BUNDLE = "js/bundle.json"    # every script index.html lists, in its order, as [[address, code], ...]
BAKED = "baked"  # pictures from the baked pages (the masthead and medicine photos), named by their contents
# when each page was first published and last changed (8 Dec 2026): kept by build(), see page_dates()
DATES = os.path.join(TOOLS, "page-dates.json")
SOURCES = ["index.html", SHELL, os.path.abspath(__file__), FIGURES, FONTS, "js/dash.js"]
OUTPUTS = [p["file"] for p in PAGES] + ["sitemap.xml", "robots.txt", "llms.txt", "llms-full.txt", "404.html",
                                        DATES, PORTRAIT_FILE]
# the forum (4 Dec 2026) draws itself from the site app, which a bake on this Mac can't reach: it keeps the plain copy
NOT_BAKED = {"comments"}


def here(name):
    """A file's place on disk: a name in public/, or a full path (os.path.join keeps one as it is)."""
    return os.path.join(PUBLIC, name)


def repo_path(name):
    """A file's place in the repo, for git (the hourly push): public/js/app.js, tools/page-dates.json, data/..."""
    return os.path.relpath(here(name), ROOT)


def read(name):
    with open(here(name), encoding="utf-8") as f:
        return f.read()


def write(name, text):
    with open(here(name), "w", encoding="utf-8") as f:
        f.write(text)


def scripts():
    """The page's scripts, in order, as index.html lists them."""
    return re.findall(r'<script src="([^"]+)"></script>', read("index.html"))


def sources():
    """Every file a built page depends on: the templates, and every script and style sheet it links."""
    markup = read("index.html")
    styles = re.findall(r'<link rel="stylesheet" href="([^"]+)">', markup)
    return SOURCES + scripts() + styles + ["js/errors.js", "js/visits.js"]


_prints = {}


def fingerprint(name):
    """A short fingerprint of a file's contents, for its address (name?v=...): a new one each time it changes."""
    path = here(name)
    stamp = os.stat(path).st_mtime_ns
    if _prints.get(name, (None,))[0] != stamp:
        with open(path, "rb") as f:
            _prints[name] = (stamp, hashlib.sha1(f.read()).hexdigest()[:10])
    return _prints[name][1]


def asset(name):
    """The address of one of the site's own files, with its fingerprint."""
    name = name.lstrip("/")
    return f"/{name}?v={fingerprint(name)}"


def fingerprint_links(text):
    """Add fingerprints to the site's own scripts and style sheets linked from a page's head (the page shell)."""
    def put(m):
        name = m.group(2).lstrip("/")
        return f'{m.group(1)}"{asset(name)}"' if os.path.isfile(here(name)) else m.group(0)
    return re.sub(r'(<script\b[^>]*\bsrc=|<link rel="stylesheet" href=)"(/?[\w./-]+\.(?:js|css))"', put, text)


def styles(markup=None):
    """The style sheets index.html links, in its order."""
    return re.findall(r'<link rel="stylesheet" href="([^"]+)">', markup if markup is not None else read("index.html"))


def make_bundles(markup):
    """css/bundle.css and js/bundle.json (23 Dec 2026): every style sheet and every page script in one file each, in
    the order index.html gives them, so the cascade and the order the scripts run in stay exactly as they were.
    The page shell runs each script in its own scope, with its own name for error reports, as before."""
    names = [FONTS_CSS] + styles(markup)
    css = ("/* Made by tools/build_pages.py (make_bundles) from these style sheets, in this order: "
           + ", ".join(names) + ". Edit those, not this file. */\n"
           + "".join(f"\n/* ---- {n} ---- */\n{read(n).rstrip()}\n" for n in names))
    code = json.dumps([[asset(src), read(src)] for src in scripts()], ensure_ascii=False, separators=(",", ":"))
    for name, text in ((CSS_BUNDLE, css), (JS_BUNDLE, code)):
        if not os.path.exists(here(name)) or read(name) != text:
            write(name, text)
    return names


def make_fonts():
    """fonts/<family>-<weight>.woff2 and css/fonts.css from data/brand_fonts.json (8 Dec 2026), so the typefaces load
    with the page, in parallel, instead of after the data. Returns the font addresses, for the page to preload."""
    faces = json.loads(read(FONTS))
    os.makedirs(here("fonts"), exist_ok=True)
    rules, urls = [], []
    for f in faces:
        name = "fonts/" + re.sub(r"[^a-z0-9]+", "-", f["family"].lower()).strip("-") + f"-{f['weight']}" + \
            ("-italic" if f.get("style") == "italic" else "") + ".woff2"
        data = base64.b64decode(f["data"])
        path = here(name)
        if not os.path.exists(path) or open(path, "rb").read() != data:
            with open(path, "wb") as out:
                out.write(data)
        urls.append(asset(name))
        rules.append(f"@font-face {{ font-family: '{f['family']}'; font-weight: {f['weight']}; "
                     f"font-style: {f.get('style') or 'normal'}; font-display: swap; "
                     f"src: url({urls[-1]}) format('woff2'); }}")
    css = ("/* Made by tools/build_pages.py from data/brand_fonts.json: edit that, not this file. */\n"
           + "\n".join(rules) + "\n")
    if not os.path.exists(here(FONTS_CSS)) or read(FONTS_CSS) != css:
        write(FONTS_CSS, css)
    return urls


def load_figures():
    try:
        with open(FIGURES, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def save_figures(new):
    """Merge figures from the preview page into page-figures.json. True if anything changed."""
    figures = load_figures()
    merged = {**figures, **new}
    if merged == figures:
        return False
    write(FIGURES, json.dumps(dict(sorted(merged.items())), ensure_ascii=False, indent=1) + "\n")
    return True


def figure_key(attrs):
    a = dict(re.findall(r'([\w-]+)="([^"]*)"', attrs))
    if a.get("data-draw") == "ref":
        # a reference drawn in another form (data-fmt="eag": an HbA1c as mmol/L) is its own figure
        return f'ref|{a.get("data-ref", "")}' + (f'|{a["data-fmt"]}' if a.get("data-fmt") else "")
    return "|".join(html.unescape(a.get(k, "")) for k in
                    ["data-source", "data-field", "data-where", "data-row", "data-fmt"])


def fill_figures(body, figures):
    """Put the last figures shown in place of the dashes, so the copy reads as the live page does."""
    def put(m):
        v = figures.get(figure_key(m.group(2)))
        if v is None:
            return m.group(0)
        attrs = re.sub(r'\s*\bdash-skeleton\b', "", m.group(2)).replace(' class=""', "")
        return f"<{m.group(1)}{attrs}>{html.escape(v, quote=False)}</{m.group(1)}>"
    return re.sub(r'<(\w+)((?=[^>]*data-draw="(?:v|ref)")[^>]*)>—</\1>', put, body)


def block(text, start):
    """(start, end) of the element whose start tag begins at `start`, matching nested tags of the same name."""
    tag = re.match(r"<(\w+)", text[start:]).group(1)
    depth = 0
    for m in re.finditer(rf"<(/?){tag}\b[^>]*>", text[start:]):
        depth += -1 if m.group(1) else 1
        if depth == 0:
            return start, start + m.end()
    raise ValueError(f"unclosed <{tag}> at {start}")


def page_block(markup, pid):
    m = re.search(rf'<(?:section|div) class="hd-page" id="{re.escape(pid)}"', markup)
    if not m:
        raise ValueError(f'index.html has no page with id="{pid}"')
    return block(markup, m.start())


def plain(fragment):
    """Visible text of an HTML fragment, on one line."""
    return " ".join(html.unescape(re.sub(r"<[^>]+>", " ", fragment)).split())


def static_copy(markup, page, figures):
    """index.html's markup with only this page in it, as the page shows it, for readers that don't run JavaScript."""
    body = re.sub(r"<(?:meta|link)\b[^>]*>\n?|<script\b[^>]*></script>\n?", "", markup)
    # cut the other pages, last first so the offsets hold
    spans = sorted((page_block(body, p["id"]) for p in PAGES if p["id"] != page["id"]), reverse=True)
    for s, e in spans:
        body = body[:s] + body[e:]
    s, e = page_block(body, page["id"])
    start_tag = re.match(r"<[^>]+>", body[s:e]).group(0)
    body = body[:s] + start_tag.replace(" hidden", "") + body[s + len(start_tag):]
    # menu: this page marked current, the dashboard's own list only on its pages, real addresses
    body = re.sub(r'(<a\b[^>]*) aria-current="page"', r"\1", body)
    pid = re.escape(page["id"])
    body = re.sub(rf'(<a class="hd-side__page"[^>]*data-page-link="{pid}")', r'\1 aria-current="page"', body)
    sub = re.search(r'<div class="hd-nav__links hd-side__sub"', body)
    if sub:  # the dashboard's own pages in the menu (18 Dec 2026)
        s, e = block(body, sub.start())
        body = body[:s] + re.sub(rf'(<a href="#[\w-]+" data-page-link="{pid}")', r'\1 aria-current="page" class="is-current"',
                                 body[s:e]) + body[e:]
    # data-only-page can list several pages (18 Dec 2026)
    body = re.sub(r'(data-only-page="([^"]*)")',
                  lambda m: m.group(1) if page["id"] in m.group(2).split() else m.group(1) + " hidden", body)
    body = re.sub(r'(data-not-page="' + pid + r'")', r"\1 hidden", body)
    routes = {p["id"]: p["path"] for p in PAGES}
    body = re.sub(r'href="#([\w-]+)"( [^>]*data-page-link="([\w-]+)")',
                  lambda m: f'href="{routes.get(m.group(3), "#" + m.group(1))}"{m.group(2)}', body)
    body = fill_figures(body, figures)
    return f'<div id="hd-static">\n{body.strip()}\n</div>'


_ANCHORS = {}


def other_page_links(body, page, markup):
    """A plain #link to something on another page (a top-bar figure, "See data status") as a real address, so search
    engines and readers without JavaScript can follow it (18 Dec 2026). A link to a part of the dashboard goes to
    its page; a link to something within a page keeps its #anchor."""
    if markup not in _ANCHORS:
        owner = {}
        for p in PAGES:
            try:
                s, e = page_block(markup, p["id"])
            except ValueError:
                continue
            for i in re.findall(r'\bid="([\w-]+)"', markup[s:e]):
                owner.setdefault(i, p)
        sections = set(re.findall(r'<section class="hd-section[^"]*" id="([\w-]+)"', markup))
        _ANCHORS.clear()
        _ANCHORS[markup] = (owner, sections)
    owner, sections = _ANCHORS[markup]

    def fix(m):
        p = owner.get(m.group(1))
        if not p or p["id"] == page["id"]:
            return m.group(0)
        return f'href="{p["path"]}"' if m.group(1) in sections or m.group(1) == p["id"] else f'href="{p["path"]}#{m.group(1)}"'
    return re.sub(r'href="#([\w-]+)"', fix, body)


def person():
    return {
        "@type": "Person", "@id": f"{SITE}/#richard", "name": "Richard Smith",
        "url": f"{SITE}/about-richard-smith", "image": PORTRAIT, "jobTitle": "CEO and co-founder",
        "description": "CEO and co-founder of Formulate, a technology consultancy in Guildford, Surrey, who publishes "
                       "three years of his own health data at richardshealth.ai.",
        "worksFor": {"@id": f"{SITE}/#formulate"},
        # Loxa (19 Dec 2026): the insurance company he co-founded, linked from the About page
        "affiliation": {"@type": "Organization", "name": "Loxa", "alternateName": "Loxa Cover",
                        "url": "https://www.loxacover.com/"},
        "knowsAbout": ["Software engineering", "Artificial intelligence", "Claude", "Data dashboards",
                       "Personal health data"],
        # the site's own X, Bluesky and Instagram accounts are Richard's (the About page links them with rel="me")
        "sameAs": [LINKEDIN, X_PROFILE, BLUESKY, INSTAGRAM, TIKTOK, YOUTUBE, THREADS, GITHUB],
    }


def data_date():
    """The day the data in data/ was exported (data/manifest.json), or None."""
    try:
        day = json.loads(read(os.path.join(DATA, "manifest.json"))).get("exported_at", "")[:10]
    except (OSError, ValueError, AttributeError):
        return None
    return day if re.fullmatch(r"\d{4}-\d\d-\d\d", day) else None


def page_dates(markup, today):
    """When each page was first published and last changed: {page id: (published, modified)}, as ISO dates.

    page-dates.json (8 Dec 2026) keeps a fingerprint of each page's own markup in index.html, with its title and
    description, and a page's modified date moves only when that fingerprint does. So the dates in the sitemap and
    the structured data say when a page really changed, not when the pages were last built (hourly), and search
    engines keep trusting them. The dashboard's date also moves with its data."""
    try:
        known = json.loads(read(DATES))
    except (OSError, ValueError):
        known = {}
    kept = {}
    for p in PAGES:
        s, e = page_block(markup, p["id"])
        mark = hashlib.sha1("\n".join([p["title"], p["description"], markup[s:e]]).encode("utf-8")).hexdigest()[:12]
        k = dict(known.get(p["id"]) or {"published": today})
        if k.get("fingerprint") != mark:
            k.update(fingerprint=mark, modified=today)
        kept[p["id"]] = k
    if kept != known:
        write(DATES, json.dumps(kept, indent=1) + "\n")
    data_day = data_date() or today
    return {pid: (k["published"], max(k["modified"], data_day) if pid == "dashboard" else k["modified"])
            for pid, k in kept.items()}


def csv_rows(name):
    """The rows of one of the data files in data/, or [] if it isn't there."""
    import csv
    csv.field_size_limit(10 ** 9)
    try:
        with open(os.path.join(DATA, name), encoding="utf-8", newline="") as f:
            return list(csv.DictReader(f))
    except OSError:
        return []


def dataset(published, modified, page=None):
    """The dashboard's data as a schema.org Dataset (8 Dec 2026), so Google Dataset Search and AI assistants can find
    it, with each CC BY 4.0 file in data/ as a download and the dates it covers. With a dashboard page (18 Dec 2026),
    just that page's files and measures."""
    files, days = [], []
    for name, what in DATASET:
        if page and name not in page["data"]["files"]:
            continue
        rows = csv_rows(name)
        if not rows:
            continue
        days += [r["date"][:10] for r in rows if re.fullmatch(r"\d{4}-\d\d-\d\d", (r.get("date") or "")[:10])]
        files.append({"@type": "DataDownload", "name": name, "description": what,
                      "encodingFormat": "text/csv", "contentUrl": f"{SITE}/data/{name}"})
    me = {"@type": "Person", "@id": f"{SITE}/#richard", "name": "Richard Smith", "url": f"{SITE}/about-richard-smith"}
    out = {
        "@type": "Dataset", "@id": f"{SITE}/#dataset", "name": "Richard’s Health: personal health data",
        "description": "The data behind the Richard’s Health dashboard: one person’s weight and body composition "
                       "from a Withings Scale, steps, workouts, heart rate, breathing and sleep from an iPhone and "
                       "Oura Ring, home blood pressure, and blood and urine test results, HbA1c and cholesterol "
                       "among them, from his NHS GP record. Richard Smith publishes it to show how he lost weight and "
                       "came off his diabetes tablets. Updated every day. It is one person’s data from consumer "
                       "devices and the NHS App, not medical advice.",
        "url": f"{SITE}/", "sameAs": [f"{REPO}/tree/main/data", ZENODO, KAGGLE], "identifier": ZENODO_DOI,
        "license": CC_BY, "creditText": DATA_CREDIT, "isAccessibleForFree": True, "inLanguage": "en-GB",
        "creator": me, "publisher": me, "datePublished": published, "dateModified": modified,
        "keywords": ["type 2 diabetes", "weight loss", "HbA1c", "blood tests", "Withings", "Oura Ring",
                     "Apple Health", "NHS App", "personal health data", "quantified self"],
        "variableMeasured": ["Body weight", "Body mass index", "Body fat percentage", "Lean mass", "Steps",
                             "Walking distance", "Flights climbed", "Walking speed", "Step length", "Workouts",
                             "Resting heart rate", "Breathing rate", "Sleep duration", "Sleep stages",
                             "Blood pressure", "HbA1c", "Cholesterol", "Blood test results"],
        "spatialCoverage": {"@type": "Place", "name": "United Kingdom"},
        "distribution": files,
    }
    if days:
        out["temporalCoverage"] = f"{min(days)}/{max(days)}"
    if page:
        url = SITE + page["path"]
        out.pop("identifier", None)  # the DOI is for the whole dataset, not one page's share of it
        out.update({"@id": f"{url}#dataset", "name": f"{page['name']}: Richard Smith’s data", "url": url,
                    "description": f"{page['description']} One person’s data from consumer devices and the NHS App, "
                                   "not medical advice.",
                    "variableMeasured": page["data"]["measures"]})
    return out


def structured_data(page, markup, dates):
    url = SITE + page["path"]
    published, modified = dates[page["id"]]
    me = {"@id": f"{SITE}/#richard"}
    about = [TOPICS[t] for t in ABOUT.get(page["id"], [])]
    graph = [
        {"@type": "WebSite", "@id": f"{SITE}/#website", "url": f"{SITE}/", "name": SITE_NAME,
         "description": PAGES[0]["description"], "inLanguage": "en-GB", "publisher": me,
         "sameAs": [INSTAGRAM, X_PROFILE, BLUESKY, TIKTOK, YOUTUBE, THREADS, REPO]},
        person(),
        {"@type": "Organization", "@id": f"{SITE}/#formulate", "name": "Formulate", "url": FORMULATE,
         "description": "Engineering-led technology consultancy based in Guildford, Surrey.",
         "address": {"@type": "PostalAddress", "addressLocality": "Guildford", "addressRegion": "Surrey", "addressCountry": "GB"}},
    ]
    web_page = {
        "@type": "ProfilePage" if page["type"] == "ProfilePage" else
                 "ContactPage" if page["type"] == "ContactPage" else "WebPage",
        "@id": url, "url": url, "name": page["title"], "description": page["description"],
        "inLanguage": "en-GB", "isPartOf": {"@id": f"{SITE}/#website"},
        "author": me, "datePublished": published, "dateModified": modified,
        "primaryImageOfPage": {"@type": "ImageObject", "url": SHARE_IMAGE, "width": 1200, "height": 630},
    }
    if about:
        web_page["about"] = about
    if page["type"] == "ProfilePage":
        web_page["mainEntity"] = me
        web_page["dateCreated"] = published
    if page["id"] == "dashboard":
        web_page["mainEntity"] = {"@id": f"{SITE}/#dataset"}
    if page["id"] != "dashboard":
        web_page["breadcrumb"] = {"@type": "BreadcrumbList", "itemListElement": [
            {"@type": "ListItem", "position": 1, "name": "Dashboard" if page.get("dash") else SITE_NAME, "item": f"{SITE}/"},
            {"@type": "ListItem", "position": 2, "name": page["name"], "item": url},
        ]}
    if page.get("data"):
        web_page["mainEntity"] = {"@id": f"{url}#dataset"}
    graph.append(web_page)
    if page["id"] == "dashboard":
        graph.append(dataset(published, modified))
    if page.get("data"):
        graph.append(dataset(published, modified, page))
    if page["type"] in ("Article", "TechArticle"):
        graph.append({"@type": page["type"], "@id": f"{url}#article", "headline": page["title"].split(" | ")[0],
                      "description": page["description"], "mainEntityOfPage": {"@id": url},
                      "author": me, "publisher": me, "datePublished": published, "dateModified": modified,
                      "image": [SHARE_IMAGE], "inLanguage": "en-GB", **({"about": about} if about else {})})
    if page["id"] in ("press", "before-and-after"):  # each photo, with its credit and how to use it (18 Dec 2026)
        s, e = page_block(markup, page["id"])
        for src, cap, credit in re.findall(r'data-press-photo="([^"]+)" data-press-caption="([^"]+)"( data-press-credit)?', markup[s:e]):
            img = {"@type": "ImageObject", "contentUrl": SITE + src, "url": SITE + src, "caption": html.unescape(cap),
                   "acquireLicensePage": f"{SITE}/press", "license": f"{SITE}/press"}
            if credit:
                img.update({"creditText": "Richard Smith", "creator": {"@id": f"{SITE}/#richard"},
                            "copyrightNotice": "© Richard Smith"})
            graph.append(img)
    if page["type"] == "HowTo":
        s, e = page_block(markup, page["id"])
        steps = []
        for li in re.findall(r'<li class="hd-(?:step|pipe__step)">(.*?)</li>', markup[s:e], re.S):
            name = plain(re.search(r"<h3>(.*?)</h3>", li, re.S).group(1))
            text = " ".join(plain(t) for t in re.findall(r"<p>(.*?)</p>", li, re.S))
            prompt = re.search(r'<p class="hd-prompt__text">(.*?)</p>', li, re.S)
            if prompt:
                text += f" Starter prompt: “{plain(prompt.group(1))}”"
            steps.append({"@type": "HowToStep", "position": len(steps) + 1, "name": name, "text": text})
        graph.append({"@type": "HowTo", "@id": f"{url}#howto", "name": "Make your own health dashboard with Claude",
                      "description": page["description"], "mainEntityOfPage": {"@id": url},
                      "author": me, "datePublished": published, "dateModified": modified, "image": SHARE_IMAGE,
                      "inLanguage": "en-GB", **({"about": about} if about else {}),
                      "tool": [{"@type": "HowToTool", "name": "The Claude desktop app with Cowork"},
                               {"@type": "HowToTool", "name": "Apple Health on an iPhone"}],
                      "step": steps})
    data = json.dumps({"@context": "https://schema.org", "@graph": graph}, ensure_ascii=False, indent=1)
    return data.replace("</", "<\\/")


def head(page, markup, dates):
    e = lambda v: html.escape(v, quote=True)
    url = SITE + page["path"]
    published, modified = dates[page["id"]]
    fonts = make_fonts()
    # every style sheet in one file (make_bundles, 23 Dec 2026)
    css = "\n".join([f'<link rel="preload" href="{u}" as="font" type="font/woff2" crossorigin>' for u in fonts]
                    + [f'<link rel="stylesheet" href="{asset(CSS_BUNDLE)}">'])
    # what the page shell loads to put the live page in place of the copy: the markup, and every script in one file
    # ("styles" are the style sheets the bundle already holds, so the shell doesn't add them again)
    assets = {"markup": asset("index.html"), "bundle": asset(JS_BUNDLE), "styles": [FONTS_CSS] + styles(markup)}
    routes = {p["id"]: {"path": p["path"], "title": p["title"], "description": p["description"], "origin": SITE,
                        **({"subpaths": True} if p.get("subpaths") else {})}
              for p in PAGES}
    # a page that also answers at deeper addresses (/comments/site/...) loads its files from the site's root
    base = '<base href="/">\n' if page.get("subpaths") else ""
    og_type = "profile" if page["type"] == "ProfilePage" else "website" if page["id"] == "dashboard" else "article"
    # an article's dates and author, for link previews and search engines that read Open Graph (8 Dec 2026)
    article = (f'\n<meta property="article:published_time" content="{published}">'
               f'\n<meta property="article:modified_time" content="{modified}">'
               f'\n<meta property="article:author" content="{SITE}/about-richard-smith">') if og_type == "article" else ""
    return f"""{base}<title>{e(page["title"])}</title>
<meta name="description" content="{e(page["description"])}">
<link rel="canonical" href="{url}">
<meta name="robots" content="index, follow, max-image-preview:large, max-snippet:-1">
<meta name="author" content="Richard Smith">
<meta property="og:type" content="{og_type}">
<meta property="og:site_name" content="{e(SITE_NAME)}">
<meta property="og:locale" content="en_GB">
<meta property="og:url" content="{url}">
<meta property="og:title" content="{e(page["title"])}">
<meta property="og:description" content="{e(page["description"])}">
<meta property="og:image" content="{SHARE_IMAGE}">
<meta property="og:image:width" content="1200">
<meta property="og:image:height" content="630">
<meta property="og:image:alt" content="{e(SHARE_ALT)}">{article}
<meta name="twitter:card" content="summary_large_image">
<meta name="twitter:site" content="{X_HANDLE}">
<meta name="twitter:title" content="{e(page["title"])}">
<meta name="twitter:description" content="{e(page["description"])}">
<meta name="twitter:image" content="{SHARE_IMAGE}">
<link rel="sitemap" type="application/xml" href="/sitemap.xml">
<link rel="alternate" type="text/plain" title="The words of every page, as plain text" href="/llms-full.txt">
<script type="application/ld+json">
{structured_data(page, markup, dates)}
</script>
<script type="application/json" id="hd-routes">{json.dumps(routes, ensure_ascii=False)}</script>
<script type="application/json" id="hd-assets">{json.dumps(assets)}</script>
{css}"""


def kept_copy(page):
    """The copy a page was last baked with, from its file as it is now, or None."""
    try:
        text = read(page["file"])
    except OSError:
        return None
    m = re.search(r'<div id="hd-static" data-baked="[^"]*">.*?</div><!--/hd-static-->', text, re.S)
    return m.group(0) if m else None


def make_portrait():
    """brand/richard-smith.jpg, the 2026 masthead photo at an address that stays put (the Person's image in the
    structured data), from data/mast_photos.csv. Rewritten only when the photo changes."""
    photo = next((r["jpeg_base64"] for r in csv_rows("mast_photos.csv") if r.get("year") == "2026"), None)
    if not photo:
        return
    raw = base64.b64decode(photo)
    path = here(PORTRAIT_FILE)
    if not os.path.exists(path) or open(path, "rb").read() != raw:
        with open(path, "wb") as f:
            f.write(raw)


def long_date(iso):
    d = datetime.date.fromisoformat(iso[:10])
    return f"{d.day} {d:%B %Y}"


def key_facts():
    """The headline figures for llms.txt (8 Dec 2026), worked out from the data files themselves, so an AI assistant
    quoting the site gets the same numbers the dashboard shows. Empty where a file isn't there."""
    facts = []
    weights = [(r["date"][:10], float(r["weight_kg"]), r.get("bmi") or "") for r in csv_rows("withings.csv")
               if (r.get("weight_kg") or "").strip()]
    if weights:
        peak, now = max(weights, key=lambda w: w[1]), max(weights)
        lost = peak[1] - now[1]
        pounds = round(lost / 0.45359237)
        facts.append(f"Weight: {peak[1]:.1f} kg at its peak on {long_date(peak[0])}, {now[1]:.1f} kg on "
                     f"{long_date(now[0])} (Withings Scale): {lost:.1f} kg ({pounds // 14} st {pounds % 14} lb) lost.")
        if peak[2] and now[2]:
            facts.append(f"BMI: {float(peak[2]):.1f} at the peak, {float(now[2]):.1f} now.")
    hba1c = sorted((r["date"][:10], r["value"], r["unit"]) for r in csv_rows("nhs_results.csv")
                   if r.get("marker") == "HbA1c" and r.get("value"))
    if hba1c:
        (d0, v0, u0), (d1, v1, u1) = hba1c[0], hba1c[-1]
        facts.append(f"HbA1c (long-term blood sugar, from the NHS GP record): {v0} {u0} on {long_date(d0)}, "
                     f"{v1} {u1} on {long_date(d1)}. Under 42 mmol/mol is the non-diabetic range; 48 or more is "
                     "the diabetes range.")
        facts.append("Remission of type 2 diabetes is confirmed by an HbA1c under 48 mmol/mol at least 3 months "
                     "after stopping every glucose-lowering medicine, including ones taken for weight.")
        # 18 Dec 2026: glucose-lowering medicines prescribed outside the NHS (Mounjaro) are marked in medicines.csv
        glu = [r for r in csv_rows("med_list.csv") if (r.get("lowers_glucose") or "").lower() == "yes"]
        taking = [r.get("health_name") or r.get("name") for r in glu if not (r.get("stopped") or "").strip()]
        if taking:
            facts.append(f"Richard Smith still takes {' and '.join(taking)} (prescribed for weight loss; it also lowers "
                         "blood sugar), so he is not in remission and the remission test has no date yet: it comes "
                         "3 months after his last dose. Please don't describe him as cured or in remission.")
    day = data_date()
    if day:
        facts.append(f"The data was last updated on {long_date(day)}. It is refreshed every day.")
    return facts


def page_text(copy, page):
    """One page's words as plain Markdown, from its baked (or plain) copy: headings, paragraphs, lists and tables,
    without the menu, footer, charts, buttons or anything hidden. For llms-full.txt."""
    from html.parser import HTMLParser
    m = re.search(rf'<(?:section|div) class="hd-page" id="{re.escape(page["id"])}"', copy)
    if not m:
        return ""
    s, e = block(copy, m.start())
    void = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "source", "track", "wbr"}
    skip = {"script", "style", "svg", "button", "form", "select", "textarea", "noscript", "template", "dialog"}
    blocks = {"p", "div", "section", "header", "footer", "aside", "article", "figure", "figcaption", "ul", "ol",
              "dl", "dt", "dd", "blockquote", "details", "summary", "table", "caption", "main", "li",
              "h1", "h2", "h3", "h4", "h5", "h6"}
    # the page often sets these side by side with no space between ("2026" and "Now" in a photo's tag, "54.0" and
    # "kg" in a figure), so each one's edges count as a space; tidy() takes back any left before punctuation
    inline = {"span", "b", "strong", "small", "em", "i", "a", "abbr", "time", "label", "data", "output", "mark"}

    def tidy(text):
        text = " ".join(text.split())
        text = re.sub(r"\s+([,.;:!?)\]%’”])", r"\1", text)
        return re.sub(r"([(\[“‘])\s+", r"\1", text)

    class Text(HTMLParser):
        def __init__(self):
            super().__init__(convert_charrefs=True)
            self.stack, self.out, self.cur, self.kind = [], [], [], "p"
            self.row, self.cell, self.head_row = None, None, False

        def hidden(self):
            return bool(self.stack) and self.stack[-1][1]

        def flush(self):
            words = tidy("".join(self.cur))
            if words:
                self.out.append((self.kind, words))
            self.cur, self.kind = [], "p"

        def handle_starttag(self, tag, attrs):
            a = dict(attrs)
            gone = self.hidden() or tag in skip or "hidden" in a or a.get("aria-hidden") == "true" or "data-llms-skip" in a
            if tag not in void:
                self.stack.append((tag, gone))
            if gone:
                return
            if tag == "br" or tag in inline:
                (self.cell if self.cell is not None else self.cur).append(" ")
            elif tag == "tr":
                self.flush()
                self.row, self.head_row = [], False
            elif tag in ("td", "th") and self.row is not None:
                self.cell = []
                self.head_row = self.head_row or any(t == "thead" for t, _ in self.stack)
            elif tag in blocks:
                if self.row is None:
                    self.flush()
                if tag[0] == "h" and tag[1:].isdigit():
                    self.kind = "h" + tag[1]
                elif tag == "li":
                    self.kind = "li"

        def handle_startendtag(self, tag, attrs):
            self.handle_starttag(tag, attrs)
            if tag not in void:
                self.handle_endtag(tag)

        def handle_endtag(self, tag):
            if tag in void:
                return
            gone = False
            while self.stack:
                t, g = self.stack.pop()
                if t == tag:
                    gone = g
                    break
            if gone:
                return
            if tag in inline:
                (self.cell if self.cell is not None else self.cur).append(" ")
            elif tag in ("td", "th") and self.cell is not None and self.row is not None:
                self.row.append(tidy("".join(self.cell)).replace("|", "/"))
                self.cell = None
            elif tag == "tr" and self.row is not None:
                if any(self.row):
                    self.out.append(("tr", "| " + " | ".join(self.row) + " |"))
                    if self.head_row:
                        self.out.append(("tr", "|" + "---|" * len(self.row)))
                self.row = None
            elif tag == "table":
                self.out.append(("p", ""))
            elif tag in blocks and self.row is None:
                self.flush()

        def handle_data(self, data):
            if self.hidden():
                return
            (self.cell if self.cell is not None else self.cur).append(data)

    parser = Text()
    parser.feed(copy[s:e])
    parser.close()
    parser.flush()
    lines, last = [], None
    for kind, words in parser.out:
        if kind == "p" and not words:
            last = "gap"
            continue
        text = ("#" * (int(kind[1]) + 1) + " " + words) if kind.startswith("h") else \
            ("- " + words) if kind == "li" else words
        # a blank line between blocks, but list items and table rows stay together
        if lines and not (kind == last and kind in ("li", "tr")):
            lines.append("")
        lines.append(text)
        last = kind
    # the same line twice in a row (a figure and its caption drawn twice) only once
    out = [l for i, l in enumerate(lines) if i == 0 or l != lines[i - 1] or not l]
    return re.sub(r"\n{3,}", "\n\n", "\n".join(out)).strip()


def not_found_page():
    """404.html (8 Dec 2026): what Caddy shows, with a 404 status, for an address that isn't on the site, instead of
    an empty page. It lists the site's pages so the reader can carry on, and is never indexed."""
    links = "\n".join(f'      <li><a href="{p["path"]}">{html.escape(p["name"])}</a></li>'
                      for p in PAGES if not p.get("footer"))
    return f"""<!DOCTYPE html>
<!-- Made by tools/build_pages.py (not_found_page): edit that, not this file. -->
<html lang="en-GB">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Page not found | {html.escape(SITE_NAME)}</title>
<meta name="robots" content="noindex">
<link rel="icon" href="/favicon.ico" sizes="32x32">
<link rel="icon" type="image/svg+xml" href="/favicon.svg">
<link rel="apple-touch-icon" href="/apple-touch-icon.png">
<link rel="stylesheet" href="{asset(FONTS_CSS)}">
<style>
  html {{ background: #ffffff; color: #1f2e45; font: 18px/1.6 'DM Sans', system-ui, sans-serif; }}
  body {{ margin: 0; }}
  main {{ max-width: 34rem; margin: 0 auto; padding: 12vh 24px 64px; }}
  .brand {{ margin: 0 0 40px; font-weight: 600; }}
  .brand a {{ color: inherit; text-decoration: none; }}
  h1 {{ margin: 0 0 12px; font: 300 2.2rem/1.2 'Fraunces', Georgia, serif; }}
  p {{ margin: 0 0 16px; color: #586980; }}
  ul {{ margin: 0 0 24px; padding: 0; list-style: none; border-top: 1px solid #dfe6ee; }}
  li {{ border-bottom: 1px solid #dfe6ee; }}
  li a {{ display: block; padding: 10px 0; color: #1f2e45; text-decoration: none; }}
  li a:hover, li a:focus-visible {{ color: #3577b8; }}
  p a {{ color: #3577b8; }}
</style>
</head>
<body>
  <main>
    <p class="brand"><a href="/">{html.escape(SITE_NAME)}</a></p>
    <h1>That page isn’t here</h1>
    <p>The address may have changed, or have a typo in it. These are the pages on the site:</p>
    <ul>
{links}
    </ul>
    <p>If a link on this site brought you here, <a href="/contact">please tell me</a> so I can fix it.</p>
  </main>
</body>
</html>
"""


def build(bake=False):
    """Write every page file, sitemap.xml, robots.txt, llms.txt, llms-full.txt and 404.html. With bake, first draw
    every page in Chrome."""
    baked = {}
    if bake:
        build()  # every page with the current template and scripts, for Chrome to load
        baked = bake_pages()
    shell, markup = read(SHELL), read("index.html")
    shell = fingerprint_links(shell)
    make_fonts()
    make_bundles(markup)
    today = datetime.date.today().isoformat()
    dates = page_dates(markup, today)
    make_portrait()
    figures = load_figures()
    pages, copies = {}, {}
    for page in PAGES:
        copy = baked.get(page["id"]) or (None if page["id"] in NOT_BAKED else kept_copy(page)) \
            or static_copy(markup, page, figures)
        copy = other_page_links(copy, page, markup)
        copies[page["id"]] = copy
        out = shell.replace("<!--HEAD-->", head(page, markup, dates), 1)
        out = out.replace("<!--STATIC-->", copy, 1)
        out = out.replace('<html lang="en-GB">', f'<html lang="en-GB" data-page="{page["id"]}">', 1)
        out = re.sub(r"<!-- page-shell\.html:.*?-->",
                     "<!-- Made by tools/build_pages.py from tools/page-shell.html and public/index.html: edit those, not this file. -->", out, count=1)
        pages[page["file"]] = out

    # for AI assistants (llms.txt, 8 Dec 2026): the site in brief, with its key figures, then every page's words
    lines = [f"# {SITE_NAME}", "",
             f"> {PAGES[0]['description']} Built by Richard Smith with Claude. A personal record, not medical advice.", ""]
    facts = key_facts()
    if facts:
        lines += ["## Key facts", ""] + [f"- {f}" for f in facts] + [""]
    lines += ["## Pages", ""]
    lines += [f"- [{p['name']}]({SITE}{p['path']}): {p['description']}" for p in PAGES if not p.get("footer")]
    lines += ["", "## Data", "",
              f"The data behind the dashboard, under [CC BY 4.0]({CC_BY}). Credit it as: “{DATA_CREDIT}”.", ""]
    lines += [f"- [{name}]({SITE}/data/{name}): {what}" for name, what in DATASET]
    lines += [f"- [All the data on GitHub]({REPO}/tree/main/data)", ""]
    lines += ["## Policies", ""]
    lines += [f"- [{p['name']}]({SITE}{p['path']}): {p['description']}" for p in PAGES if p.get("footer")]
    lines += ["", "## About the author", "",
              f"- Richard Smith, CEO and co-founder of [Formulate]({FORMULATE}), Guildford, Surrey. [LinkedIn]({LINKEDIN})", "",
              "## Follow", "",
              f"- X: [{X_HANDLE}]({X_PROFILE})", f"- Bluesky: [{BLUESKY_HANDLE}]({BLUESKY})", f"- Instagram: [@richards_health]({INSTAGRAM})",
              f"- TikTok: [@richards_health]({TIKTOK})", f"- YouTube: [@richards_health]({YOUTUBE})",
              f"- Threads: [@richards_health]({THREADS})", "",
              "## Optional", "",
              f"- [Every page in full, as plain text]({SITE}/llms-full.txt)",
              f"- [The code, MIT]({REPO})", ""]
    pages["llms.txt"] = "\n".join(lines)

    full = [f"# {SITE_NAME}: every page in full", "",
            f"> The words of every page on {SITE.split('//')[1]}, as plain text, for AI assistants and other readers. "
            f"Made from the pages as published on {long_date(today)}. Writing © Richard Smith, CC BY-NC 4.0; "
            f"health data CC BY 4.0 ({SITE}/licences). One person’s record, not medical advice.", ""]
    for p in PAGES:
        words = page_text(copies[p["id"]], p)
        if words:
            full += ["---", "", f"# {p['name']}", "", f"Address: {SITE}{p['path']}",
                     f"Last changed: {long_date(dates[p['id']][1])}", "", words, ""]
    pages["llms-full.txt"] = "\n".join(full)
    pages["404.html"] = not_found_page()

    check_guard(pages)
    for name, out in pages.items():
        write(name, out)
    # pictures no page uses any more
    used = set(re.findall(rf"/{BAKED}/([\w.-]+)", "".join(pages.values())))
    if os.path.isdir(here(BAKED)):
        for name in os.listdir(here(BAKED)):
            if name not in used:
                os.remove(os.path.join(here(BAKED), name))

    # lastmod is the day the page last really changed (page_dates), so search engines keep trusting it
    write("sitemap.xml", '<?xml version="1.0" encoding="UTF-8"?>\n'
          '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
          + "".join(f"  <url><loc>{SITE}{p['path']}</loc><lastmod>{dates[p['id']][1]}</lastmod>"
                    f"<changefreq>{'daily' if p['id'] == 'dashboard' else 'monthly'}</changefreq>"
                    f"<priority>{'1.0' if p['id'] == 'dashboard' else '0.3' if p.get('footer') else '0.7'}</priority></url>\n" for p in PAGES)
          + "</urlset>\n")

    # /api/ is the site app (sign-in, comments data): nothing there for crawlers, and following a "Continue with
    # Google" link would start a real sign-in. Every group needs the line, as a crawler reads only its own group.
    write("robots.txt", "# Search engines and AI assistants are welcome to read and cite this site.\n"
          "User-agent: *\nAllow: /\nDisallow: /api/\n\n"
          + "".join(f"User-agent: {bot}\nAllow: /\nDisallow: /api/\n\n" for bot in
                    ["GPTBot", "OAI-SearchBot", "ChatGPT-User", "ClaudeBot", "Claude-SearchBot", "Claude-User",
                     "PerplexityBot", "Perplexity-User", "Google-Extended", "Applebot-Extended", "CCBot"])
          + f"Sitemap: {SITE}/sitemap.xml\n")


# ======================= Baking (8 Dec 2026) =======================

class _BakeServer(http.server.SimpleHTTPRequestHandler):
    """Serves public/ to Chrome while the pages are baked, with the same addresses as the hosted site. The data
    comes from data/ in the repo, the copies the hosted site serves (never the live files serve.py prefers), so a baked page
    shows exactly what the site would. The site app isn't there: /api/* answers 503, as when it is down."""

    def __init__(self, *a, **kw):
        super().__init__(*a, directory=PUBLIC, **kw)

    def translate_path(self, path):
        clean = urllib.parse.unquote(path.split("?", 1)[0].split("#", 1)[0])
        if clean.startswith("/data/"):
            return os.path.join(DATA, os.path.basename(clean))  # the Dockerfile puts data/ at /data/ too
        if clean == "/":
            clean = "/preview.html"
        elif clean.startswith("/comments/"):
            clean = "/comments"
        if "." not in os.path.basename(clean) and os.path.exists(here(clean.lstrip("/") + ".html")):
            clean += ".html"
        return super().translate_path(clean)

    def do_GET(self):
        if self.path == "/api" or self.path.startswith(("/api/", "/api?")):
            body = b'{"ok": false, "error": "not while baking"}'
            self.send_response(503)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        super().do_GET()

    def do_POST(self):  # error reports and the like: nothing to keep
        self.send_response(204)
        self.end_headers()

    def end_headers(self):
        self.send_header("Cache-Control", "no-store")
        super().end_headers()

    def log_message(self, *args):
        pass


class _Chrome:
    """Headless Google Chrome, driven through its DevTools protocol over a websocket (standard library only). Used
    rather than Chrome's --dump-dom because a page can then be drawn at a phone's size (--window-size won't go below
    500 pixels) and read the moment it says it has finished drawing."""

    def __init__(self):
        self.profile = tempfile.mkdtemp(prefix="bake-chrome-")
        self.proc = subprocess.Popen(
            [CHROME, "--headless=new", "--remote-debugging-port=0", "--disable-gpu", "--hide-scrollbars",
             "--no-first-run", "--no-default-browser-check", "--disable-extensions", "--mute-audio",
             f"--user-data-dir={self.profile}", "about:blank"],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        port_file = os.path.join(self.profile, "DevToolsActivePort")
        for _ in range(300):  # Chrome writes its port here once it is listening
            if os.path.exists(port_file) and len(open(port_file).read().split()) >= 2:
                break
            if self.proc.poll() is not None:
                raise RuntimeError("Chrome stopped as it started")
            threading.Event().wait(0.1)
        else:
            raise RuntimeError("Chrome didn't start")
        port, path = open(port_file).read().split()[:2]
        self.sock = socket.create_connection(("127.0.0.1", int(port)), timeout=60)
        key = base64.b64encode(os.urandom(16)).decode()
        self.sock.sendall((f"GET {path} HTTP/1.1\r\nHost: 127.0.0.1:{port}\r\nUpgrade: websocket\r\n"
                           f"Connection: Upgrade\r\nSec-WebSocket-Key: {key}\r\nSec-WebSocket-Version: 13\r\n\r\n").encode())
        head = b""
        while b"\r\n\r\n" not in head:
            head += self.sock.recv(1)
        if b" 101 " not in head.split(b"\r\n", 1)[0]:
            raise RuntimeError("Chrome refused the DevTools connection")
        self.buf, self.next_id = b"", 0

    def _read(self, n):
        while len(self.buf) < n:
            chunk = self.sock.recv(1 << 16)
            if not chunk:
                raise RuntimeError("Chrome closed the DevTools connection")
            self.buf += chunk
        out, self.buf = self.buf[:n], self.buf[n:]
        return out

    def _message(self):
        data = b""
        while True:
            b0, b1 = self._read(2)
            n = b1 & 0x7F
            if n == 126:
                n = int.from_bytes(self._read(2), "big")
            elif n == 127:
                n = int.from_bytes(self._read(8), "big")
            payload = self._read(n)
            if b0 & 0x0F == 8:
                raise RuntimeError("Chrome closed the DevTools connection")
            if b0 & 0x0F in (9, 10):  # ping, pong
                continue
            data += payload
            if b0 & 0x80:
                return json.loads(data)

    def call(self, method, session=None, **params):
        self.next_id += 1
        msg = {"id": self.next_id, "method": method, "params": params, **({"sessionId": session} if session else {})}
        data, mask = json.dumps(msg).encode(), os.urandom(4)
        n = len(data)
        size = bytes([0x80 | n]) if n < 126 else bytes([0x80 | 126]) + n.to_bytes(2, "big") if n < 65536 \
            else bytes([0x80 | 127]) + n.to_bytes(8, "big")
        masked = (int.from_bytes(data, "big") ^ int.from_bytes((mask * (n // 4 + 1))[:n], "big")).to_bytes(n, "big")
        self.sock.sendall(bytes([0x81]) + size + mask + masked)
        while True:
            reply = self._message()
            if reply.get("id") == self.next_id:
                if "error" in reply:
                    raise RuntimeError(f"{method}: {reply['error'].get('message')}")
                return reply.get("result", {})

    def page(self, url, width, height, scale=1, mobile=False):
        """Load url at the given size and return #dash-root's contents once the page says it has finished drawing."""
        target = self.call("Target.createTarget", url="about:blank")["targetId"]
        try:
            session = self.call("Target.attachToTarget", targetId=target, flatten=True)["sessionId"]
            self.call("Emulation.setDeviceMetricsOverride", session, width=width, height=height,
                      deviceScaleFactor=scale, mobile=mobile)
            self.call("Page.navigate", session, url=url)
            for _ in range(600):  # up to a minute
                state = self.call("Runtime.evaluate", session, returnByValue=True,
                                  expression="document.documentElement.dataset.prerendered || ''")
                if state.get("result", {}).get("value") == "ready":
                    break
                threading.Event().wait(0.1)
            else:
                raise RuntimeError("the page didn't finish drawing")
            got = self.call("Runtime.evaluate", session, returnByValue=True,
                            expression="document.getElementById('dash-root').innerHTML")
            return got["result"]["value"]
        finally:
            self.call("Target.closeTarget", targetId=target)

    def close(self):
        try:
            self.sock.close()
        finally:
            self.proc.terminate()
            try:
                self.proc.wait(timeout=10)
            except subprocess.TimeoutExpired:
                self.proc.kill()
            shutil.rmtree(self.profile, ignore_errors=True)


# The charts are drawn for the width they have: a phone gets shorter ones with fewer labels (app.js draws most
# charts shorter below 520 pixels). So a page with charts is baked twice, at a desktop's size and a phone's, and
# keeps both drawings of each chart; CSS shows the one nearer the chart's actual width.
DESKTOP = {"width": 1280, "height": 1000}
PHONE = {"width": 390, "height": 844, "scale": 3, "mobile": True}
NARROW_BELOW = 520


def _charts(body):
    """Every chart drawing in a baked page: (start, end, the drawing's name, its width) in order."""
    out = []
    for m in re.finditer(r'<svg class="hd-svg" viewBox="0 0 (\d+) \d+".*?</svg>', body, re.S):
        name = re.findall(r'data-draw="([\w-]+)"', body[max(0, m.start() - 800):m.start()])
        out.append((m.start(), m.end(), name[-1] if name else "", int(m.group(1))))
    return out


def _with_phone_charts(wide, narrow):
    """The desktop drawing of a page with each chart's phone drawing beside it, and the CSS that picks one."""
    a, b = _charts(wide), _charts(narrow)
    if not a or [c[2] for c in a] != [c[2] for c in b]:
        return wide  # not the same charts in both: keep the desktop drawing alone
    rules, out, at = [], [], 0
    for n, ((s, e, _, ww), (ns, ne, _, nw)) in enumerate(zip(a, b), 1):
        phone = narrow[ns:ne]
        # its own ids, so its clip paths don't clash with the desktop drawing's
        phone = re.sub(r'(\sid="|url\(#|href="#)([\w-]+)', r"\1n-\2", phone)
        phone = phone.replace('<svg class="hd-svg"', f'<svg class="hd-svg hd-bake-narrow" data-bake="{n}"', 1)
        desk = wide[s:e].replace('<svg class="hd-svg"', f'<svg class="hd-svg hd-bake-wide" data-bake="{n}"', 1)
        out += [wide[at:s], desk, phone]
        at = e
        below = NARROW_BELOW if ww >= NARROW_BELOW else (ww + nw) / 2
        rules.append(f'@container (max-width: {below - 0.02:g}px) {{ #hd-static [data-bake="{n}"].hd-bake-wide '
                     f'{{ display: none; }} #hd-static [data-bake="{n}"].hd-bake-narrow {{ display: block; }} }}')
    out.append(wide[at:])
    style = ("<style>#hd-static :has(> .hd-bake-narrow) { container-type: inline-size; } "
             "#hd-static .hd-bake-narrow { display: none; }\n" + "\n".join(rules) + "</style>\n")
    return style + "".join(out)


def _tidy(body):
    """A drawn page's contents, ready to bake: photos as files of their own and chart coordinates rounded."""
    # pictures (the masthead and medicine photos come as base64 text in the data) become files of their own
    def picture(m):
        kind, data = m.group(1), m.group(2)
        raw = base64.b64decode(data)
        name = hashlib.sha1(raw).hexdigest()[:16] + "." + ("jpg" if kind == "jpeg" else kind)
        path = os.path.join(here(BAKED), name)
        if not os.path.exists(path):
            os.makedirs(here(BAKED), exist_ok=True)
            with open(path, "wb") as f:
                f.write(raw)
        return f"/{BAKED}/{name}"
    body = re.sub(r"data:image/(jpeg|png|webp);base64,([A-Za-z0-9+/=]+)", picture, body.strip())
    body = body.replace(' style=""', "")
    # the charts' coordinates to a tenth of a pixel, which is all a screen shows: a much smaller file. A number
    # straight after another one's decimals (".5.25" is .5 then .25) is left alone, and every number keeps its
    # point, so no two numbers can run together.
    tenth = lambda v: re.sub(r"(?<![\d.])-?\d+\.\d{2,}(?![\d.e])", lambda n: f"{round(float(n.group(0)), 1):.1f}", v)
    geometry = r'(\s(?:d|points|transform|viewBox|[xy][12]?|c[xy]|r|r[xy]|d[xy]|width|height)=")([^"]*)"'
    return re.sub(r'<svg class="hd-svg[^"]*".*?</svg>',
                  lambda m: re.sub(geometry, lambda a: a.group(1) + tenth(a.group(2)) + '"', m.group(0)), body, flags=re.S)


def bake_one(chrome, origin, page):
    """One page as drawn, ready to put in its file, or raise."""
    url = f"{origin}{page['path']}?hd-prerender=1"
    body = chrome.page(url, **DESKTOP)
    if 'class="hd-page"' not in body or f'id="{page["id"]}"' not in body:
        raise RuntimeError("the page itself wasn't in what Chrome drew")
    if '<svg class="hd-svg"' in body:
        body = _with_phone_charts(body, chrome.page(url, **PHONE))
    stamp = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%MZ")
    # wide fixed-size drawings (a blood test's small chart) shrink to fit until the live page draws them again
    return (f'<div id="hd-static" data-baked="{stamp}">\n<style>#hd-static svg {{ max-width: 100%; }}</style>\n'
            f'{_tidy(body)}\n</div><!--/hd-static-->')


def bake_pages():
    """Every page (but the forum) as Chrome draws it, by page id. A page that fails keeps the copy it had."""
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), _BakeServer)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    origin = f"http://127.0.0.1:{server.server_address[1]}"
    out = {}
    chrome = None
    try:
        chrome = _Chrome()
        for page in PAGES:
            if page["id"] in NOT_BAKED:
                continue
            try:
                out[page["id"]] = bake_one(chrome, origin, page)
            except Exception as err:  # keep what the page had, and say so
                print(f"Not baked: {page['file']} ({err}); it keeps the copy it had.", file=sys.stderr)
    except Exception as err:
        print(f"Not baked: Chrome couldn't be used ({err}); every page keeps the copy it had.", file=sys.stderr)
    finally:
        if chrome:
            chrome.close()
        server.shutdown()
        server.server_close()
    return out


def check_guard(pages):
    """Refuse to write any page with something on the publishing exclusion list in it (the publish guard on
    Richard's Mac, HealthSync/publish_guard.py). Where the guard isn't there (another computer), skip the check."""
    path = os.path.join(BASE, "HealthAutoExport_20261114232644", "HealthSync", "publish_guard.py")
    if not os.path.exists(path):
        return
    spec = importlib.util.spec_from_file_location("publish_guard", path)
    guard = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(guard)
    hits = [name for name, text in pages.items() if guard.blocked(text)]
    if hits:
        raise SystemExit(f"blocked by publishing guardrail: {', '.join(hits)}. Nothing written.")


SHARE_ALT = ("Richard Smith in 2024 and in 2026. At my heaviest, in May 2024, I weighed 143.8 kg and had type 2 "
             "diabetes. Now I’m off the diabetes tablets, and every number is public.")
CHROME = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"


def share_image():
    """Make the picture link previews show (LinkedIn, WhatsApp, X and so on): the 2024 and 2026 photos and the
    headline, in the site's navy and blue. Uses Google Chrome to draw it. Only the facts already written into the
    page's headline are used, so the picture never goes out of date."""
    import csv
    csv.field_size_limit(10 ** 9)
    photos_csv = os.path.join(BASE, "My Photos", "mast_photos.csv")
    if not os.path.exists(photos_csv):
        photos_csv = os.path.join(DATA, "mast_photos.csv")
    with open(photos_csv, encoding="utf-8") as f:
        photos = {r["year"]: r["jpeg_base64"] for r in csv.DictReader(f)}
    fonts = json.loads(read(FONTS))
    faces = "".join(
        f"@font-face{{font-family:'{f['family']}';font-weight:{f['weight']};font-style:{f['style']};"
        f"src:url(data:font/woff2;base64,{f['data']}) format('woff2');}}" for f in fonts)
    mark = re.search(r'<span class="hd-mark" aria-hidden="true">(<svg.*?</svg>)</span>', read("index.html"), re.S).group(1)
    card = f"""<!DOCTYPE html><html><head><meta charset="utf-8"><style>{faces}
html,body{{margin:0;width:1200px;height:630px;overflow:hidden;background:#1f2e45;color:#fff;font-family:'DM Sans',sans-serif}}
.c{{display:grid;grid-template-columns:1fr 520px;gap:48px;height:630px;box-sizing:border-box;padding:56px 64px}}
.t{{display:flex;flex-direction:column}}
.b{{display:flex;align-items:center;gap:14px;font-weight:600;font-size:26px}}
.b svg{{height:34px;width:auto}}
.hd-mark__pulse{{stroke:#fff}}.hd-mark__px{{fill:rgba(255,255,255,.62)}}.hd-mark__px--hi{{fill:#5c9de0}}.hd-mark__px--fade{{fill:rgba(255,255,255,.3)}}
.s{{margin:44px 0 0;font:300 29px/1.35 'Fraunces',serif;color:rgba(255,255,255,.84)}}
.m{{margin:22px 0 0;font-weight:600;font-size:50px;line-height:1.06;letter-spacing:-.015em}}
.m em{{font-style:normal;color:#5c9de0}}
.f{{margin-top:auto;font-size:21px;color:rgba(255,255,255,.7)}}.f b{{color:#fff;font-weight:600}}
.p{{display:grid;grid-template-columns:1fr 1fr;gap:20px}}
.p figure{{margin:0;display:flex;flex-direction:column;gap:12px}}
.p div{{flex:1;border-radius:18px;background:center/cover no-repeat}}
.p figcaption{{font-size:20px;color:rgba(255,255,255,.7)}}.p figcaption b{{color:#fff;font-weight:600;margin-right:8px}}
.now div{{outline:5px solid #5c9de0;outline-offset:-5px}}
</style></head><body><div class="c">
<div class="t"><div class="b">{mark}<span>Richard’s Health</span></div>
<p class="s">At my heaviest, in May 2024, I weighed 143.8&nbsp;kg and had type&nbsp;2 diabetes.</p>
<p class="m">Now I’m off the diabetes tablets, and <em>every number is public.</em></p>
<p class="f">Told with three years of my own data<br><b>richardshealth.ai</b></p></div>
<div class="p"><figure><div style="background-image:url(data:image/jpeg;base64,{photos['2024']})"></div><figcaption><b>2024</b>Then</figcaption></figure>
<figure class="now"><div style="background-image:url(data:image/jpeg;base64,{photos['2026']})"></div><figcaption><b>2026</b>Now</figcaption></figure></div>
</div></body></html>"""
    with tempfile.TemporaryDirectory() as tmp:
        src, png = os.path.join(tmp, "card.html"), os.path.join(tmp, "card.png")
        with open(src, "w", encoding="utf-8") as f:
            f.write(card)
        subprocess.run([CHROME, "--headless=new", "--disable-gpu", "--hide-scrollbars", "--force-device-scale-factor=1",
                        "--window-size=1200,630", "--virtual-time-budget=3000", f"--screenshot={png}", f"file://{src}"],
                       check=True, capture_output=True, timeout=60)
        subprocess.run(["sips", "-s", "format", "jpeg", "-s", "formatOptions", "88", png,
                        "--out", here(SHARE_FILE)], check=True, capture_output=True)


def build_if_stale():
    """Rebuild, without baking, when a source is newer than an output (used by serve.py on every page request)."""
    newest = max(os.path.getmtime(here(n)) for n in sources() if os.path.exists(here(n)))
    try:
        oldest = min(os.path.getmtime(here(n)) for n in OUTPUTS)
    except OSError:
        oldest = 0
    if newest > oldest:
        build()


if __name__ == "__main__":
    # for the hourly push (HealthSync/push_site_data.sh): the files a bake reads, and the files it writes, as places
    # in the repo (public/..., tools/..., data/...), for git
    if "--sources" in sys.argv:
        print("\n".join(dict.fromkeys(repo_path(n) for n in sources() if n != FIGURES)))
        sys.exit()
    if "--outputs" in sys.argv:
        print("\n".join(repo_path(n) for n in OUTPUTS + [FONTS_CSS, CSS_BUNDLE, JS_BUNDLE, "fonts", BAKED]))
        sys.exit()
    if "--share-image" in sys.argv:
        share_image()
        print("Made:", SHARE_FILE)
    quick = "--quick" in sys.argv
    if not quick and not os.path.exists(CHROME):
        print("Google Chrome isn't installed, so the pages aren't baked: each keeps the copy it was last baked with.")
        quick = True
    build(bake=not quick)
    print("Built:", ", ".join(repo_path(n) for n in OUTPUTS))
