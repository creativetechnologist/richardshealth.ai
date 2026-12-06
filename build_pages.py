#!/usr/bin/env python3
"""Build one file per menu page, so each has its own address, title, description and structured data.

Run:  python3 build_pages.py      (serve.py also runs it whenever index.html, page-shell.html or this file changes)

From page-shell.html and index.html it writes:
  preview.html                      the home page: the health dashboard (Caddy serves it at /)
  <slug>.html                       one per site page (Caddy serves it at /<slug>)
  sitemap.xml, robots.txt, llms.txt for search engines and AI assistants

Each file carries a copy of its own page's words in the HTML, so search engines and AI crawlers that don't run
JavaScript can read it, with the figures the page last showed in the local preview (page-figures.json, which
serve.py keeps up to date). In the browser the live page replaces that copy as soon as it loads.
Commit the generated files: the hosted site (Dockerfile, Caddyfile) serves them as they are.
"""
import datetime
import html
import json
import os
import re

HERE = os.path.dirname(os.path.abspath(__file__))
SITE = "https://richardshealth.ai"
SITE_NAME = "Richard’s Health"
SHARE_FILE = "brand/richards-health-share.jpg"  # 1200 x 630, made by: python3 build_pages.py --share-image
SHARE_IMAGE = f"{SITE}/{SHARE_FILE}"
LINKEDIN = "https://www.linkedin.com/in/richardsmithtechnologist"
INSTAGRAM = "https://www.instagram.com/richards_health/"  # the site's own account (6 Dec 2026)
FORMULATE = "https://www.formulatedigital.co.uk/"

# The menu pages. id is the section id in index.html. Titles stay under about 60 characters and descriptions
# under about 160, so search results show them whole.
PAGES = [
    {
        "id": "dashboard", "path": "/", "file": "preview.html", "type": "WebPage",
        "name": "Health dashboard",
        "title": "Richard’s Health: weight loss and type 2 diabetes, in data",
        "description": "How Richard Smith lost 54 kg (8 stone) and came off his diabetes medicines, told with three years of his own data: Withings Scale, Oura Ring, iPhone and NHS record.",
    },
    {
        "id": "why", "path": "/why-i-built-my-health-dashboard", "type": "WebPage",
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
        "title": "Technical setup: Railway, Claude, Python and more | Richard’s Health",
        "description": "Everything this health site runs on: Claude, VS Code, Git and GitHub, Railway, Docker, Caddy, Python, FastAPI, PostgreSQL and SQLite, and what each does.",
    },
    {
        "id": "about-richard", "path": "/about-richard-smith", "type": "ProfilePage",
        "name": "About Richard",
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
    # where the data comes from (6 Dec 2026): every mention of these on the site links to its page
    {
        "id": "withings-scale", "path": "/withings-scale", "type": "WebPage",
        "name": "Withings Scale",
        "title": "The Withings Scale: where my weight data comes from | Richard’s Health",
        "description": "How the Withings Scale at home measures my weight and body fat, how each reading reaches this dashboard, and what to bear in mind when reading the figures.",
    },
    {
        "id": "oura-ring", "path": "/oura-ring", "type": "WebPage",
        "name": "Oura Ring",
        "title": "The Oura Ring: my heart rate, breathing and sleep data | Richard’s Health",
        "description": "How the Oura Ring I wear day and night tracks my heart rate, breathing, sleep and steps, how its data reaches this dashboard, and its limits.",
    },
    {
        "id": "nhs-app-and-website", "path": "/nhs-app-and-website", "type": "WebPage",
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

FIGURES = "page-figures.json"
SOURCES = ["index.html", "page-shell.html", "build_pages.py", FIGURES]
OUTPUTS = [p["file"] for p in PAGES] + ["sitemap.xml", "robots.txt", "llms.txt"]


def read(name):
    with open(os.path.join(HERE, name), encoding="utf-8") as f:
        return f.read()


def write(name, text):
    with open(os.path.join(HERE, name), "w", encoding="utf-8") as f:
        f.write(text)


def load_figures():
    try:
        with open(os.path.join(HERE, FIGURES), encoding="utf-8") as f:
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
    # menu: this page marked current, the dashboard's section list only on the dashboard, real addresses
    body = body.replace(' aria-current="page"', "")
    body = re.sub(
        rf'(<a class="hd-side__page"[^>]*data-page-link="{re.escape(page["id"])}")', r'\1 aria-current="page"', body)
    if page["id"] != "dashboard":
        body = re.sub(r'(data-only-page="(?!' + re.escape(page["id"]) + r'")[^"]*")', r"\1 hidden", body)
    body = re.sub(r'(data-not-page="' + re.escape(page["id"]) + r'")', r"\1 hidden", body)
    routes = {p["id"]: p["path"] for p in PAGES}
    body = re.sub(r'href="#([\w-]+)"( [^>]*data-page-link="([\w-]+)")',
                  lambda m: f'href="{routes.get(m.group(3), "#" + m.group(1))}"{m.group(2)}', body)
    body = fill_figures(body, figures)
    return f'<div id="hd-static">\n{body.strip()}\n</div>'


def person():
    return {
        "@type": "Person", "@id": f"{SITE}/#richard", "name": "Richard Smith",
        "url": f"{SITE}/about-richard-smith", "jobTitle": "CEO and co-founder",
        "worksFor": {"@id": f"{SITE}/#formulate"}, "sameAs": [LINKEDIN],
    }


def structured_data(page, markup, today):
    url = SITE + page["path"]
    graph = [
        {"@type": "WebSite", "@id": f"{SITE}/#website", "url": f"{SITE}/", "name": SITE_NAME,
         "description": PAGES[0]["description"], "inLanguage": "en-GB", "publisher": {"@id": f"{SITE}/#richard"},
         "sameAs": [INSTAGRAM]},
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
        "author": {"@id": f"{SITE}/#richard"}, "dateModified": today,
        "primaryImageOfPage": {"@type": "ImageObject", "url": SHARE_IMAGE, "width": 1200, "height": 630},
    }
    if page["type"] == "ProfilePage":
        web_page["mainEntity"] = {"@id": f"{SITE}/#richard"}
    if page["id"] == "dashboard":
        web_page["about"] = [{"@type": "MedicalCondition", "name": "Type 2 diabetes"},
                             {"@type": "Thing", "name": "Weight loss"}]
    if page["id"] != "dashboard":
        web_page["breadcrumb"] = {"@type": "BreadcrumbList", "itemListElement": [
            {"@type": "ListItem", "position": 1, "name": SITE_NAME, "item": f"{SITE}/"},
            {"@type": "ListItem", "position": 2, "name": page["name"], "item": url},
        ]}
    graph.append(web_page)
    if page["type"] == "TechArticle":
        graph.append({"@type": "TechArticle", "@id": f"{url}#article", "headline": page["name"],
                      "description": page["description"], "mainEntityOfPage": {"@id": url},
                      "author": {"@id": f"{SITE}/#richard"}, "dateModified": today, "image": SHARE_IMAGE})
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
                      "tool": [{"@type": "HowToTool", "name": "The Claude desktop app with Cowork"},
                               {"@type": "HowToTool", "name": "Apple Health on an iPhone"}],
                      "step": steps})
    data = json.dumps({"@context": "https://schema.org", "@graph": graph}, ensure_ascii=False, indent=1)
    return data.replace("</", "<\\/")


def head(page, markup, today):
    e = lambda v: html.escape(v, quote=True)
    url = SITE + page["path"]
    css = "\n".join(f'<link rel="stylesheet" href="{h}">'
                    for h in re.findall(r'<link rel="stylesheet" href="([^"]+)">', markup))
    routes = {p["id"]: {"path": p["path"], "title": p["title"], "description": p["description"], "origin": SITE,
                        **({"subpaths": True} if p.get("subpaths") else {})}
              for p in PAGES}
    # a page that also answers at deeper addresses (/comments/site/...) loads its files from the site's root
    base = '<base href="/">\n' if page.get("subpaths") else ""
    return f"""{base}<title>{e(page["title"])}</title>
<meta name="description" content="{e(page["description"])}">
<link rel="canonical" href="{url}">
<meta name="robots" content="index, follow, max-image-preview:large, max-snippet:-1">
<meta name="author" content="Richard Smith">
<meta property="og:type" content="{"profile" if page["type"] == "ProfilePage" else "website" if page["id"] == "dashboard" else "article"}">
<meta property="og:site_name" content="{e(SITE_NAME)}">
<meta property="og:locale" content="en_GB">
<meta property="og:url" content="{url}">
<meta property="og:title" content="{e(page["title"])}">
<meta property="og:description" content="{e(page["description"])}">
<meta property="og:image" content="{SHARE_IMAGE}">
<meta property="og:image:width" content="1200">
<meta property="og:image:height" content="630">
<meta property="og:image:alt" content="{e(SHARE_ALT)}">
<meta name="twitter:card" content="summary_large_image">
<meta name="twitter:title" content="{e(page["title"])}">
<meta name="twitter:description" content="{e(page["description"])}">
<meta name="twitter:image" content="{SHARE_IMAGE}">
<link rel="sitemap" type="application/xml" href="/sitemap.xml">
<script type="application/ld+json">
{structured_data(page, markup, today)}
</script>
<script type="application/json" id="hd-routes">{json.dumps(routes, ensure_ascii=False)}</script>
{css}"""


def build():
    shell, markup = read("page-shell.html"), read("index.html")
    today = datetime.date.today().isoformat()
    figures = load_figures()
    for page in PAGES:
        out = shell.replace("<!--HEAD-->", head(page, markup, today), 1)
        out = out.replace("<!--STATIC-->", static_copy(markup, page, figures), 1)
        out = out.replace('<html lang="en-GB">', f'<html lang="en-GB" data-page="{page["id"]}">', 1)
        out = re.sub(r"<!-- page-shell\.html:.*?-->",
                     "<!-- Made by build_pages.py from page-shell.html and index.html: edit those, not this file. -->", out, count=1)
        write(page["file"], out)

    write("sitemap.xml", '<?xml version="1.0" encoding="UTF-8"?>\n'
          '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
          + "".join(f"  <url><loc>{SITE}{p['path']}</loc><lastmod>{today}</lastmod>"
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

    lines = [f"# {SITE_NAME}", "",
             f"> {PAGES[0]['description']} Built by Richard Smith with Claude. A personal record, not medical advice.", "",
             "## Pages", ""]
    lines += [f"- [{p['name']}]({SITE}{p['path']}): {p['description']}" for p in PAGES if not p.get("footer")]
    lines += ["", "## Policies", ""]
    lines += [f"- [{p['name']}]({SITE}{p['path']}): {p['description']}" for p in PAGES if p.get("footer")]
    lines += ["", "## About the author", "",
              f"- Richard Smith, CEO and co-founder of [Formulate]({FORMULATE}), Guildford, Surrey. [LinkedIn]({LINKEDIN})", ""]
    write("llms.txt", "\n".join(lines))


SHARE_ALT = ("Richard in 2024 and in 2026. Three years ago I weighed 143 kg (22 stone) and my diabetes was out "
             "of control. I am no longer diabetic, and I’ve lost 54 kg (8 stone).")
CHROME = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"


def share_image():
    """Make the picture link previews show (LinkedIn, WhatsApp, X and so on): the 2024 and 2026 photos and the
    headline, in the site's navy and blue. Uses Google Chrome to draw it. Only the facts already written into the
    page's headline are used, so the picture never goes out of date."""
    import base64
    import csv
    import subprocess
    import tempfile
    csv.field_size_limit(10 ** 9)
    photos_csv = os.path.join(os.path.dirname(HERE), "My Photos", "mast_photos.csv")
    if not os.path.exists(photos_csv):
        photos_csv = os.path.join(HERE, "data", "mast_photos.csv")
    with open(photos_csv, encoding="utf-8") as f:
        photos = {r["year"]: r["jpeg_base64"] for r in csv.DictReader(f)}
    fonts = json.loads(read("data/brand_fonts.json"))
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
<p class="s">Three years ago I weighed 143&nbsp;kg (22&nbsp;stone) and my diabetes was out of control.</p>
<p class="m">I am no longer diabetic, and I’ve lost <em>54&nbsp;kg</em> (8&nbsp;stone).</p>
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
                        "--out", os.path.join(HERE, SHARE_FILE)], check=True, capture_output=True)


def build_if_stale():
    """Rebuild when a source is newer than an output (used by serve.py on every page request)."""
    newest = max(os.path.getmtime(os.path.join(HERE, n)) for n in SOURCES if os.path.exists(os.path.join(HERE, n)))
    try:
        oldest = min(os.path.getmtime(os.path.join(HERE, n)) for n in OUTPUTS)
    except OSError:
        oldest = 0
    if newest > oldest:
        build()


if __name__ == "__main__":
    import sys
    if "--share-image" in sys.argv:
        share_image()
        print("Made:", SHARE_FILE)
    build()
    print("Built:", ", ".join(OUTPUTS))
