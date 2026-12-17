#!/usr/bin/env python3
"""Build the ACTLC events list and session pages from tools/events.json.

Writes: events/index.html (list + JSON-LD), events-main/<slug>/index.html and
event.ics for events that have a session page. Safe to run repeatedly.
Times are stored local to each event's IANA timezone; member-country clocks are
computed here (system tz database), not in the browser, so old browser tz data
cannot show a wrong time.        Usage: python3 tools/build_events.py
"""
import datetime as dt, hashlib, html, json, os, re, sys
from urllib.parse import quote
from zoneinfo import ZoneInfo
from images import picture_images
from mobile_chrome import replace_mobile_chrome
from home_mobile import home_mobile
from distil import distil, undistil

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = json.load(open(os.path.join(ROOT, "tools", "events.json"), encoding="utf-8"))
SITE, EMAIL = DATA["site"], DATA["register_email"]
PHONE = "+971 43 487 445"
UTC = dt.timezone.utc
NOW = dt.datetime.now(UTC)

def svg(d, sw="1.8"):
    return ('<svg aria-hidden="true" focusable="false" viewBox="0 0 24 24" fill="none" stroke="currentColor" '
            f'stroke-width="{sw}" stroke-linecap="round" stroke-linejoin="round">{d}</svg>')
I_PERSON = svg('<circle cx="12" cy="8" r="4"/><path d="M4 21a8 8 0 0 1 16 0"/>')
I_CLOCK = svg('<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/>', "2")
I_CALPLUS = svg('<rect x="3" y="4.5" width="18" height="17" rx="2.5"/><path d="M3 9h18M8 2.5v4M16 2.5v4M12 13v5M9.5 15.5h5"/>')
I_CHEV = svg('<path d="m15 18-6-6 6-6"/>', "2.2")

esc = lambda s: html.escape(s, quote=True)

# ---------------------------------------------------------------- model
class Ev:
    def __init__(self, d):
        self.__dict__.update(d)
        z = ZoneInfo(self.tz)
        self.s = dt.datetime.fromisoformat(self.start).replace(tzinfo=z)
        self.e = dt.datetime.fromisoformat(self.end).replace(tzinfo=z)
        self.past = self.e <= NOW
        self.url = f"{SITE}/events-main/{self.detail}/" if self.detail else f"{SITE}/events/#ev-{self.id}"
        self.mailto = f"mailto:{EMAIL}?subject=" + quote("Registration: " + self.title)
    iso = staticmethod(lambda t: t.isoformat(timespec="seconds"))
    def gmt(self):
        h = self.s.utcoffset().total_seconds() / 3600
        return "GMT" + ("+" if h >= 0 else "−") + (f"{abs(h):g}")
    def duration(self):
        m = int((self.e - self.s).total_seconds() // 60); h, mm = divmod(m, 60)
        if mm == 0: return f"{h} hour" + ("s" if h != 1 else "")
        return (f"{h} h " if h else "") + f"{mm} min"
    def hm(self, t): return t.strftime("%H:%M")
    def long_date(self): return f"{self.s:%A}, {self.s.day} {self.s:%B %Y}"
    def initials(self):
        w = [x for x in re.split(r"\s+", self.speaker) if not re.match(r"^(Dr|Prof|Mr|Ms|Mrs)\.?$", x)]
        return (w[0][0] + w[-1][0]).upper() if w else "?"
    def lead_and_body(self):
        first, rest = self.overview[0], self.overview[1:]
        m = re.match(r"^(.+?[.?!])\s+(.*)$", first, re.S)
        lead, tail = (m.group(1), m.group(2)) if m else (first, "")
        return lead, ([tail] if tail else []) + rest

EVENTS = sorted((Ev(e) for e in DATA["events"]), key=lambda e: e.s)

# ---------------------------------------------------------------- html helpers
def block_span(h, start):
    """(start, end) of the balanced <div> beginning at index start."""
    depth = 0
    for m in re.finditer(r"<div\b|</div\s*>", h[start:]):
        depth += 1 if m.group(0).startswith("<div") else -1
        if depth == 0: return start, start + m.end()
    raise ValueError("unbalanced div")

def asset_version(name):
    import hashlib
    return hashlib.sha1(open(os.path.join(ROOT, "actlc-assets", name), "rb").read()).hexdigest()[:10]

INTER_CSS = "wp-content/uploads/elementor/google-fonts/css/inter-local.css"

def ensure_head(h, rel, events, body_class=None, styles=()):
    """(Re)write our <head> links. Versioned by content hash so browsers never keep a stale copy.
       styles: extra stylesheets for pages that need no script (the resources page)."""
    h = re.sub(r'<link\b[^>]*\bid="acx-(?:css|site|inter|events|resources|mobile|mobile-home|mobile-forms|look)"[^>]*>\n?', "", h)
    h = re.sub(r'<script\b[^>]*\bid="acx-(?:js|reveal|search|mobile-js)"[^>]*></script>\n?', "", h)
    h = re.sub(r'<link\b[^>]*inter-local\.css[^>]*>\n?', "", h)          # old link at a wrong depth
    tags = [f'<link rel="stylesheet" id="acx-inter" href="{rel}{INTER_CSS}"/>',
            f'<link rel="stylesheet" id="acx-site" href="{rel}actlc-assets/site.css?v={asset_version("site.css")}"/>',
            f'<script id="acx-search" src="{rel}actlc-assets/search.js?v={asset_version("search.js")}" data-index="{rel}actlc-assets/search-index.json?v={asset_version("search-index.json")}" defer></script>',
            f'<link rel="stylesheet" id="acx-mobile" href="{rel}actlc-assets/mobile.css?v={asset_version("mobile.css")}" media="(max-width: 760px)"/>',
            f'<script id="acx-mobile-js" src="{rel}actlc-assets/mobile.js?v={asset_version("mobile.js")}" defer></script>']
    if events:
        tags += [f'<link rel="stylesheet" id="acx-css" href="{rel}actlc-assets/events.css?v={asset_version("events.css")}"/>',
                 f'<script id="acx-js" src="{rel}actlc-assets/events.js?v={asset_version("events.js")}" defer></script>']
    tags += [f'<link rel="stylesheet" id="acx-{n[:-4]}" href="{rel}actlc-assets/{n}?v={asset_version(n)}"/>' for n in styles]
    tags.append(f'<link rel="stylesheet" id="acx-look" href="{rel}actlc-assets/look.css?v={asset_version("look.css")}"/>')   # last: the conference page's look
    h = h.replace("</head>", "\n".join(tags) + "\n</head>", 1)
    if body_class:
        m = re.search(r'<body class="([^"]*)"', h)
        if m and body_class not in m.group(1).split():
            h = h[:m.start(1)] + m.group(1) + " " + body_class + h[m.end(1):]
    return h

def fix_events_nav(h, rel):
    """Menu 'Events' links must open the events list from any depth (copied pages pointed at themselves)."""
    pat = re.compile(r'(<a\b[^>]*?\bhref=")[^"]*("[^>]*>\s*(?:<i\b[^>]*></i>\s*)?<span>Events</span>)')
    return pat.sub(lambda m: m.group(1) + rel + "events/index.html" + m.group(2), h)

CONF_MENU = {"Speakers": "speakers", "Registration": "registration", "Conference Themes": "tracks",
             "Sponsorship Opportunities": "sponsorship", "Contact Us": "contact"}

def fix_conference_nav(h, rel, here):
    """Conference submenu items all opened the top of the page: point each at its section."""
    target = r'(?:index\.html)?(?:#[^"]*)?' if here else r'[^"]*conference/index\.html(?:#[^"]*)?'
    pat = re.compile(r'(<a\b[^>]*?\bhref=")' + target + r'("[^>]*>\s*(?:<i\b[^>]*></i>\s*)?<span>([^<]+)</span>)')
    def sub(m):
        if m.group(3) not in CONF_MENU: return m.group(0)
        return m.group(1) + ("" if here else rel + "conference/index.html") + "#" + CONF_MENU[m.group(3)] + m.group(2)
    return pat.sub(sub, h)

def footer_html(rel):
    col = lambda title, links: (f'<div class="acx-foot-col"><h2 class="acx-foot-h">{title}</h2><ul>' +
                                "".join(f'<li><a href="{rel}{href}">{label}</a></li>' for label, href in links) + "</ul></div>")
    return f"""<div class="acx acx-footer">
<div class="acx-foot-in">
<div class="acx-foot-top">
<a class="acx-foot-brand" href="{rel}index.html"><img src="{rel}conference/assets/img/logo-white.png" width="520" height="193" alt="Arab Teaching and Learning Consortium" loading="lazy" decoding="async"/></a>
<nav class="acx-foot-nav" aria-label="Footer">
{col("Explore", [("Home", "index.html"), ("Webinars", "events/index.html"), ("Conference", "conference/index.html"), ("Registration", "registration/index.html")])}
<div class="acx-foot-col"><h2 class="acx-foot-h">Contact</h2><ul>
<li><a href="tel:+97143487445">{PHONE}</a></li>
<li><a href="mailto:{EMAIL}">{EMAIL}</a></li>
</ul><address>Centre for Faculty Development and Learning Innovation<br/>Abu Dhabi University, P.O. Box 59911<br/>Khalifa City, Abu Dhabi, UAE</address></div>
</nav>
</div>
<div class="acx-foot-bottom"><p>Copyright © {NOW.year} Arab Consortium</p></div>
</div>
</div>"""

def replace_footer(h, rel):
    m = re.search(r'<div class="(?:footer-widget-area bb-footer|acx acx-footer)"', h)
    if not m: return h, False
    s, e = block_span(h, m.start())
    return h[:s] + footer_html(rel) + h[e:], True

def site_pages():
    pages = ["index.html"] + sorted(p for p in os.listdir(ROOT) if os.path.isfile(os.path.join(ROOT, p, "index.html")))
    pages = [p if p.endswith(".html") else f"{p}/index.html" for p in pages]
    pages += sorted(f"events-main/{d}/index.html" for d in os.listdir(os.path.join(ROOT, "events-main")))
    pages += workshop_pages()
    return [p for p in pages if 'id="masthead"' in open(os.path.join(ROOT, p), encoding="utf-8", errors="ignore").read()]

def workshop_pages():
    """Conference workshop pages: conference/<slug>/index.html."""
    base = os.path.join(ROOT, "conference")
    return sorted(f"conference/{d}/index.html" for d in os.listdir(base) if os.path.isfile(os.path.join(base, d, "index.html")))

def cf_decode(hexstr):
    b = bytes.fromhex(hexstr); return "".join(chr(c ^ b[0]) for c in b[1:])

def fix_cloudflare_email(h):
    """Cloudflare's email obfuscation was never mirrored: turn protected addresses back into mailto links."""
    a = re.compile(r'<a\b[^>]*href="[^"]*cdn-cgi/l/email-protection[^"]*"[^>]*>\s*<span class="__cf_email__" data-cfemail="([0-9a-f]+)">[^<]*</span>\s*</a>')
    h = a.sub(lambda m: f'<a href="mailto:{cf_decode(m.group(1))}">{cf_decode(m.group(1))}</a>', h)
    h = re.sub(r'<a\b[^>]*data-cfemail="([0-9a-f]+)"[^>]*>[^<]*</a>',
               lambda m: f'<a href="mailto:{cf_decode(m.group(1))}">{cf_decode(m.group(1))}</a>', h)
    h = re.sub(r'<span class="__cf_email__" data-cfemail="([0-9a-f]+)">[^<]*</span>', lambda m: cf_decode(m.group(1)), h)
    # Buttons whose mailto: Cloudflare rewrote lose the address in the mirror; every decoded address on the site is EMAIL.
    h = re.sub(r'href="[^"]*cdn-cgi/l/email-protection[^"]*"', f'href="mailto:{EMAIL}"', h)
    return h

def drop_dead_font_links(h):
    """The theme's Google Fonts links point outside the site and always fail; Inter is served locally."""
    return re.sub(r'<link\b[^>]*href="(?:\.\./)*fonts\.googleapis\.com/[^"]*"[^>]*>\n?', "", h)

def home_html(limit=3):
    up = [e for e in EVENTS if not e.past]
    return (f'<div class="acx acx-home-root" data-limit="{limit}">\n<ol class="acx-list">\n' +
            "\n".join(row(e, "") for e in up) + "\n</ol>\n" +
            f'<p class="acx-empty"{" hidden" if up else ""}>No upcoming webinars right now.</p>\n'
            f'<p class="acx-home-more"><a class="acx-link" href="events/index.html"><span class="acx-more-d">See all upcoming webinars</span><span class="acx-more-m">See all webinars</span></a></p>\n</div>')

def build_home():
    p = os.path.join(ROOT, "index.html"); h = open(p, encoding="utf-8").read()
    m = re.search(r'<div class="(?:mec-wrap mec-skin-list-container" id="mec_skin_5739|acx acx-home-root")', h)
    assert m, "homepage events list not found"
    s, e = block_span(h, m.start())
    open(p, "w", encoding="utf-8").write(h[:s] + home_html() + h[e:])
    return p

def build_conference():
    import sys; sys.path.insert(0, os.path.join(ROOT, "tools"))
    from conference_page import build_conference as _bc
    return _bc(ROOT)

def build_resources():
    import sys; sys.path.insert(0, os.path.join(ROOT, "tools"))
    from resources_page import build_resources as _br
    return _br(ROOT, block_span, EMAIL)

def plain_buttons(h):
    """Take out the old sliding-label wrapper; the button is its text."""
    h = re.sub(r'<span class="acx-btn-t">([\s\S]*?)</span>(?=</(?:a|button)>)', r"\1", h)
    return re.sub(r'(<(?:a|button)\b[^>]*?) data-label="[^"]*"', r"\1", h)

def same_logo(h, rel):
    """The bar shows the same logo file, at the same size, as the conference page."""
    img = f'<img alt="Arab Teaching and Learning Consortium" class="bb-logo" src="{rel}conference/assets/img/logo.png" width="389" height="136"/>'
    def sub(m): return img if 'class="bb-logo"' in m.group(0) else m.group(0)
    h = re.sub(r'<picture\b[\s\S]*?</picture>', sub, h)
    return re.sub(r'<img\b[^>]*\bclass="bb-logo"[^>]*>', img, h)

def build_site():
    done = []
    for page in site_pages():
        p = os.path.join(ROOT, page)
        rel = "../" * page.count("/")
        h = undistil(open(p, encoding="utf-8").read())   # before home_mobile() copies legacy text into the phone blocks
        h = fix_events_nav(h, rel)
        h = fix_conference_nav(h, rel, page == "conference/index.html")
        h = fix_cloudflare_email(h)
        # Member cards: the host label belongs to ADU, Abu Dhabi Campus (it was baked into the PSU image)
        h = h.replace("actlc-assets/logos/cards/UAEU.webp", "wp-content/uploads/2025/04/UAEU.webp")
        h = h.replace("wp-content/uploads/2025/04/PSU.webp", "actlc-assets/logos/cards/PSU.webp").replace("wp-content/uploads/2025/04/ADU.webp", "actlc-assets/logos/cards/ADU.webp")
        h = drop_dead_font_links(h)
        h = same_logo(plain_buttons(h), rel)
        h, has_footer = replace_footer(h, rel)
        h = replace_mobile_chrome(h, rel, page, EMAIL, PHONE)
        if page == "index.html": h = home_mobile(h)
        h = distil(h, page)
        h = version_images(h, page)
        h = picture_images(h, page)
        is_list, is_res = page == "events/index.html", page == "resources/index.html"
        is_detail = page.startswith("events-main/") or page in workshop_pages()
        h = ensure_head(h, rel, is_list or is_detail or page == "index.html",
                        "acx-page-list" if is_list else "acx-page-detail" if is_detail else "acx-page-res" if is_res else "acx-page-reg" if page.startswith("registration/") else None,
                        ("events.css", "resources.css") if is_res else ("mobile-home.css",) if page == "index.html" else ("mobile-forms.css",) if page.startswith("registration/") else ())
        open(p, "w", encoding="utf-8").write(h)
        done.append(f"{page}{'' if has_footer else ' (no theme footer)'}")
    return done

LOCAL_IMG = re.compile(r'(?<![\w:/.-])((?:\.\./)*[\w-][\w./-]*\.(?:png|jpe?g|webp|gif|svg|avif))(?:\?v=[0-9a-f]+)?')

def version_images(h, page):
    """Every local picture URL carries its content hash, so a replaced picture gets a new URL."""
    def sub(m):
        f = os.path.normpath(os.path.join(ROOT, os.path.dirname(page), m.group(1)))
        if not os.path.isfile(f): return m.group(1)
        return m.group(1) + "?v=" + hashlib.sha1(open(f, "rb").read()).hexdigest()[:8]
    def attr(m): return m.group(1) + LOCAL_IMG.sub(sub, m.group(2)) + m.group(3)
    h = re.sub(r'(https?://[^"\s)]+\.(?:png|jpe?g|webp|gif|svg|avif))\?v=[0-9a-f]{8}\b', r"\1", h)   # remote pictures are not ours to version
    h = re.sub(r'<img\b[^>]*>', lambda m: re.sub(r'(\b(?:src|srcset|data-src|data-srcset)=")([^"]*)(")', attr, m.group(0)), h)
    return re.sub(r'url\((["\']?)([^)"\']+)', lambda m: "url(" + m.group(1) + LOCAL_IMG.sub(sub, m.group(2)), h)

FRESH_JS = ('(function(){var m=document.querySelector(\'meta[name="actlc-build"]\');if(!m||!window.fetch)return;'
            'var busy=0;function check(){if(busy)return;busy=1;fetch(m.getAttribute("data-src"),{cache:"no-store"})'
            '.then(function(r){return r.ok?r.json():null}).then(function(j){busy=0;if(!j||j.v===m.content)return;'
            'var k="actlc-reload-"+j.v;try{if(sessionStorage.getItem(k))return;sessionStorage.setItem(k,"1")}catch(e){}'
            'location.reload()}).catch(function(){busy=0})}check();'
            'addEventListener("pageshow",function(e){if(e.persisted)check()});'
            'document.addEventListener("visibilitychange",function(){if(document.visibilityState==="visible")check()})})();')

def stamp_build():
    """One stamp for the whole build. A page opened from memory (phone tab restore, back button,
       in-app browser) asks actlc-assets/version.json for the live stamp and reloads once if it changed."""
    strip = lambda h: re.sub(r'<meta name="actlc-build"[^>]*>\n?<script id="acx-fresh">[^<]*</script>\n?', "", h)
    pages = site_pages() + ["conference/index.html"]   # the conference page has its own header and footer, so it is not in site_pages()
    texts = {p: strip(open(os.path.join(ROOT, p), encoding="utf-8").read()) for p in pages}
    sha = hashlib.sha1()
    for p in pages: sha.update(texts[p].encode())
    for n in sorted(os.listdir(os.path.join(ROOT, "actlc-assets"))):
        f = os.path.join(ROOT, "actlc-assets", n)
        if os.path.isfile(f) and n != "version.json": sha.update(open(f, "rb").read())
    base = os.path.join(ROOT, "conference", "assets")
    for d, _, fs in sorted(os.walk(base)):
        for n in sorted(fs): sha.update(open(os.path.join(d, n), "rb").read())
    v = sha.hexdigest()[:12]
    for p in pages:
        rel = "../" * p.count("/")
        tag = f'<meta name="actlc-build" content="{v}" data-src="{rel}actlc-assets/version.json"/>\n<script id="acx-fresh">{FRESH_JS}</script>\n'
        open(os.path.join(ROOT, p), "w", encoding="utf-8").write(texts[p].replace("</head>", tag + "</head>", 1))
    open(os.path.join(ROOT, "actlc-assets", "version.json"), "w").write(json.dumps({"v": v}))
    return v

def replace_jsonld(h, obj, marker):
    # drop hand-written Event blocks and any previous generated block, then insert ours before </head>
    h = re.sub(r'<script type="application/ld\+json">\s*\{\s*"@context":\s*"http://schema.org",\s*"@type":\s*"Event"[\s\S]*?</script>\s*', "", h)
    h = re.sub(rf'<script type="application/ld\+json" id="{marker}">[\s\S]*?</script>\s*', "", h)
    tag = f'<script type="application/ld+json" id="{marker}">{json.dumps(obj, ensure_ascii=False)}</script>\n'
    return h.replace("</head>", tag + "</head>", 1)

def event_ld(e):
    return {"@type": "Event", "name": e.title, "startDate": Ev.iso(e.s), "endDate": Ev.iso(e.e),
            "eventStatus": "https://schema.org/EventScheduled",
            "eventAttendanceMode": "https://schema.org/OnlineEventAttendanceMode",
            "location": {"@type": "VirtualLocation", "url": e.url},
            "organizer": {"@type": "Organization", "name": e.org},
            "performer": {"@type": "Person", "name": e.speaker},
            "description": " ".join(e.overview), "url": e.url}

# ---------------------------------------------------------------- events list
# People with a portrait in conference/assets/img, and the logo of each university (laptop events list)
FACES = {"Dr. Mohammad Fteiha": "mohammad-fteiha", "Dr. Nina Abdulrazzak": "nina-abdul-razzak", "Dr. Hoda Mostafa": "hoda-mostafa", "Dr. Narimane Hadj-Hamou": "narimane-hadj-hamou",
         "Mahinour Ezzat": "mahinour-ezzat", "Dr. Saed Alrabaee": "saed-alrabaee", "Dr. Connie Mitchell": "connie-mitchell"}
ORGS = {"American University of Bahrain": "ajub", "CLICKS": "clicks", "American University of Sharjah": "aus", "Prince Sultan University": "psu", "Abu Dhabi University": "adu",
        "American University in Cairo": "auc", "United Arab Emirates University": "uaeu", "Ajman University": "au", "Al Akhawayn University": "aau"}

PHOTOS = ("students", "mentor", "lab", "graduates")   # actlc-assets/photos; a webinar can name its own with "photo" in events.json

def row(e, base, full=False):
    """One webinar. full=True (events page) adds what the laptop layout shows: the photo behind the date, the speaker's portrait, the university's logo."""
    art = face = logo = year = ""
    if full:
        if not e.past:
            k = getattr(e, "photo", None) or PHOTOS[int(e.id) % len(PHOTOS)]; art = f'<span class="acx-ph is-{k}"><img src="{base}actlc-assets/photos/{k}-1400.webp" alt="" loading="lazy" decoding="async"></span>'; year = f'<span class="acx-y"> {e.s.year}</span>'
        if e.speaker in FACES: face = f'<img class="acx-face" src="{base}conference/assets/img/{FACES[e.speaker]}-head.webp" alt="" width="112" height="112" loading="lazy">'
        if e.org in ORGS: logo = f'<img class="acx-ul" src="{base}actlc-assets/logos/{ORGS[e.org]}.png" alt="" loading="lazy">'
    has_page = bool(e.detail)
    link = f"{base}events-main/{e.detail}/index.html" if has_page else e.mailto
    title_href = "" if (e.past and not has_page) else f' href="{esc(link)}"'
    btn = "View details" if has_page else "Register"
    return f"""<li class="acx-ev{' is-past' if e.past else ''}{' has-page' if has_page else ''}" id="ev-{e.id}" data-start="{Ev.iso(e.s)}" data-end="{Ev.iso(e.e)}">
<time class="acx-date" datetime="{e.s:%Y-%m-%d}">{art}<span class="acx-d">{e.s.day}</span><span class="acx-m">{e.s:%B}{year}</span><span class="acx-ms">{e.s:%b}</span><span class="acx-w">{e.s.year if e.past else format(e.s, "%A")}</span></time>
<div class="acx-body">
<h3 class="acx-title"><a{title_href}>{esc(e.title)}</a></h3>
<ul class="acx-meta">
<li>{I_PERSON}{face}<span><b>{esc(e.speaker)}</b> · {esc(e.org)}</span></li>
<li>{I_CLOCK}<span><span class="acx-wd">{e.s:%a} · </span><span class="acx-tnum">{e.hm(e.s)} – {e.hm(e.e)}</span> {esc(e.zone_label)}<span class="acx-live" hidden>Live now</span></span></li>
</ul>
</div>
<div class="acx-act"><a class="acx-btn" href="{esc(link)}">{btn}</a>{f'<a class="acx-btn acx-reg-m" href="{esc(link)}">Register</a>' if has_page else ""}<span class="acx-ended">{I_CLOCK}Ended</span></div>{logo}
</li>"""

def list_html():
    up = [e for e in EVENTS if not e.past]
    past = sorted((e for e in EVENTS if e.past), key=lambda e: e.e, reverse=True)
    months, out = {}, []
    for e in up: months.setdefault(e.s.strftime("%Y%m"), []).append(e)
    for key, evs in months.items():
        label = evs[0].s.strftime("%B %Y")
        out.append(f'<section class="acx-month" aria-labelledby="acx-m-{key}"><h2 class="acx-h2" id="acx-m-{key}">{label}</h2>\n'
                   f'<ol class="acx-list">\n' + "\n".join(row(e, "../", True) for e in evs) + "\n</ol></section>")
    return f"""<div class="acx acx-list-root" id="acx-events">
<p class="acx-list-note">All webinars are online.</p>
<section class="acx-panel" id="acx-panel-up" data-panel="upcoming" aria-label="Upcoming webinars">
{chr(10).join(out)}
<p class="acx-empty"{' hidden' if up else ''}>No upcoming webinars right now.</p>
</section>
<section class="acx-panel acx-panel-past" id="past" data-panel="past" aria-labelledby="acx-past-h">
<h2 class="acx-h2 acx-past-h" id="acx-past-h">Past webinars <span class="acx-count" data-count="past">{len(past)}</span></h2>
<ol class="acx-list" id="acx-past-list">
{chr(10).join(row(e, "../", True) for e in past)}
</ol>
</section>
</div>"""

def build_list():
    p = os.path.join(ROOT, "events", "index.html")
    h = open(p, encoding="utf-8").read()
    i = h.find('<div class="acx acx-list-root"')
    if i < 0:  # first run: replace the plugin list and the old inline override <style>
        j = h.find('<div class="mec-wrap mec-skin-list-container" id="mec_skin_5117">')
        k = h.rfind("<style>", 0, j)
        assert j > 0 and k > 0 and "Readability override" in h[k:j], "old list not found"
        _, end = block_span(h, j); i = k
    else:
        _, end = block_span(h, i)
    h = h[:i] + list_html() + h[end:]
    h = replace_jsonld(h, {"@context": "https://schema.org", "@graph": [event_ld(e) for e in EVENTS]}, "acx-events-jsonld")
    open(p, "w", encoding="utf-8").write(h)
    return p

# ---------------------------------------------------------------- session pages
def ics(e):
    def fold(line):
        b, out, first = line.encode(), [], True
        while len(b) > (75 if first else 74):
            n = 75 if first else 74
            while (b[n] & 0xC0) == 0x80: n -= 1
            out.append((b"" if first else b" ") + b[:n]); b, first = b[n:], False
        out.append((b"" if first else b" ") + b)
        return "\r\n".join(x.decode() for x in out)
    t = lambda s: s.replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,")
    z = lambda d: d.astimezone(UTC).strftime("%Y%m%dT%H%M%SZ")
    lines = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//ACTLC//Events//EN", "CALSCALE:GREGORIAN", "METHOD:PUBLISH",
             "BEGIN:VEVENT", f"UID:{e.detail}@ac-tlc.org", "DTSTAMP:" + z(dt.datetime.fromisoformat(DATA["published"].replace("Z", "+00:00"))), f"DTSTART:{z(e.s)}", f"DTEND:{z(e.e)}",
             "SUMMARY:" + t(e.title), "DESCRIPTION:" + t(f"ACTLC online webinar with {e.speaker} ({e.org}). {e.url}"),
             "LOCATION:Online", f"URL:{e.url}", "END:VEVENT", "END:VCALENDAR"]
    return "\r\n".join(fold(l) for l in lines) + "\r\n"

TEMPLATE_PAGE = "teaching-the-learner-not-the-label"

def detail_html(e):
    z = lambda d: d.astimezone(UTC).strftime("%Y%m%dT%H%M%SZ")
    gcal = ("https://calendar.google.com/calendar/render?action=TEMPLATE&text=" + quote(e.title) +
            f"&dates={z(e.s)}/{z(e.e)}&details=" + quote(f"ACTLC online webinar with {e.speaker}. {e.url}") + "&location=Online")
    # Member-country start times, one line per time, countries sharing a time grouped (event's own zone excluded)
    groups = {}
    for name, tz in DATA["member_countries"]:
        if tz == e.tz: continue
        lt = e.s.astimezone(ZoneInfo(tz)); dd = (lt.date() - e.s.date()).days
        day = " next day" if dd > 0 else " previous day" if dd < 0 else ""
        groups.setdefault(lt.strftime("%H:%M") + day, []).append(name)
    join = lambda n: n[0] if len(n) == 1 else ", ".join(n[:-1]) + " and " + n[-1]
    elsewhere = "".join(f"<span>{esc(k)} in {esc(join(v))}</span>" for k, v in groups.items())
    lead, body = e.lead_and_body()
    paras = "\n".join(f'<p class="acx-p">{esc(p)}</p>' for p in body)
    return f"""<div class="acx acx-detail" data-start="{Ev.iso(e.s)}" data-end="{Ev.iso(e.e)}" data-tz="{e.tz}">
<a class="acx-back" href="../../events/index.html">{I_CHEV}All events</a>
<h1 class="acx-h1">{esc(e.title)}</h1>
<p class="acx-byline"><span class="acx-pname">{esc(e.speaker)}</span><span class="acx-bsep"> · </span><span class="acx-borg">{esc(e.org)}</span></p>
<section class="acx-when" aria-label="Date and time">
<div class="acx-when-main">
<div class="acx-when-info">
<p class="acx-dateline"><time datetime="{e.s:%Y-%m-%d}">{e.long_date()}</time><span class="acx-status">Upcoming</span></p>
<p class="acx-bigtime"><time datetime="{Ev.iso(e.s)}">{e.hm(e.s)}</time> – <time datetime="{Ev.iso(e.e)}">{e.hm(e.e)}</time></p>
<p class="acx-when-sub">{esc(e.zone_label)} ({e.gmt()}) · {e.duration()} · Online</p>
<p class="acx-elsewhere">{elsewhere}</p>
<p class="acx-yourtime" hidden></p>
</div>
<div class="acx-actions">
<div class="acx-actions-row"><a class="acx-btn acx-btn-filled" href="{esc(e.mailto)}" title="Opens an email to {EMAIL}">Register</a><a class="acx-btn" href="event.ics" download>{I_CALPLUS}Add to Calendar</a></div>
</div>
<div class="acx-ended-note" role="note"><strong>This session has ended</strong><span>It took place on {e.long_date()}.</span><a class="acx-link" href="../../events/index.html">See upcoming events</a></div>
</div>

</section>
<section class="acx-about" aria-labelledby="acx-about-h">
<h2 class="acx-h2" id="acx-about-h">About this session</h2>
<p class="acx-lead">{esc(lead)}</p>
{paras}
</section>
<div class="acx-bar"><a class="acx-btn acx-btn-filled" href="{esc(e.mailto)}" title="Opens an email to {EMAIL}">Register</a><a class="acx-btn" href="event.ics" download aria-label="Add to Calendar">{I_CALPLUS}</a></div>
</div>"""

def new_page(e):
    """An event's first build: its page starts as a copy of the template event's page, with the head rewritten for it."""
    t = next(x for x in EVENTS if x.detail == TEMPLATE_PAGE)
    h = undistil(open(os.path.join(ROOT, "events-main", t.detail, "index.html"), encoding="utf-8").read())
    h = h.replace(t.title, esc(e.title)).replace(t.detail, e.detail)
    desc = f"{e.org} — {e.s.day} {e.s:%B %Y}. {e.lead_and_body()[0]}"
    h = re.sub(r'<meta content="[^"]*" property="og:description"/>', lambda m: f'<meta content="{esc(desc)}" property="og:description"/>', h)
    h = re.sub(r'<meta content="[^"]*" property="article:modified_time"/>\n?', "", h)
    return re.sub(r'<script class="yoast-schema-graph"[^>]*>.*?</script>\n?', "", h, flags=re.S)

# ---------------------------------------------------------------- conference workshop pages
def workshop_html(w, n, day, start, end, register):
    d = w["details"]
    people = w.get("presenters") or [w["by"].split(", ", 1)]
    who = lambda nm, rl: f'<span class="acx-pname">{esc(nm)}</span><span class="acx-bsep"> · </span><span class="acx-borg">{esc(rl)}</span>'
    byline = (f'<p class="acx-byline">{who(*people[0])}</p>' if len(people) == 1 else   # two or more presenters: one line each, still one grid cell
              '<div class="acx-byline">' + "".join(f'<p class="acx-person">{who(*x)}</p>' for x in people) + '</div>')
    paras = "\n".join(f'<p class="acx-p">{esc(p)}</p>' for p in d["overview"])
    outs = "".join(f"<li>{esc(x)}</li>" for x in d["outcomes"])
    reg = f'<a class="acx-btn acx-btn-filled" href="{esc(register)}" target="_blank" rel="noopener">Register for the conference</a>'
    return f"""<div class="acx acx-detail acx-workshop" data-start="{Ev.iso(start)}" data-end="{Ev.iso(end)}" data-tz="Asia/Dubai">
<a class="acx-back" href="../index.html#programme">{I_CHEV}Conference programme</a>
<h1 class="acx-h1">{esc(w["title"])}</h1>
{byline}
<section class="acx-when" aria-label="Date and time">
<div class="acx-when-main">
<div class="acx-when-info">
<p class="acx-dateline"><time datetime="{start:%Y-%m-%d}">{start:%A}, {start.day} {start:%B %Y}</time><span class="acx-status">Upcoming</span></p>
<p class="acx-bigtime"><time datetime="{Ev.iso(start)}">{start:%H:%M}</time> – <time datetime="{Ev.iso(end)}">{end:%H:%M}</time></p>
<p class="acx-when-sub">UAE time (GMT+4) · {esc(d["duration"])} · Abu Dhabi University</p>
<p class="acx-elsewhere"><span>Conference Day {day} · Workshop {n}</span><span>For {esc(d["audience"][:1].lower() + d["audience"][1:])}</span></p>
</div>
<div class="acx-actions">
<div class="acx-actions-row">{reg}</div>
</div>
</div>
</section>
<section class="acx-about" aria-labelledby="acx-about-h">
<h2 class="acx-h2" id="acx-about-h">About this workshop</h2>
<p class="acx-lead">{esc(d["question"])}</p>
{paras}
<h2 class="acx-h2">Workshop outcomes</h2>
<p class="acx-p">{esc(d["outcomes_lead"])}</p>
<ul class="acx-ul">{outs}</ul>
<h2 class="acx-h2">Practical takeaway</h2>
<p class="acx-p">{esc(d["takeaway"])}</p>
</section>
<div class="acx-bar">{reg}</div>
</div>"""

def build_workshops():
    """Every programme workshop with a "page" gets conference/<page>/index.html, laid out like a session page."""
    c = json.load(open(os.path.join(ROOT, "tools", "conference.json"), encoding="utf-8"))
    tz, built = ZoneInfo("Asia/Dubai"), []
    for dn, day in enumerate(c["programme"]["days"], 1):
        date = dt.datetime.strptime(re.search(r"\d{1,2} \w+ \d{4}", day["date"]).group(0), "%d %B %Y")
        for it in day["items"]:
            for n, w in enumerate(it.get("workshops", []), 1):
                if not w.get("page"): continue
                t0, t1 = (dt.datetime.combine(date.date(), dt.time.fromisoformat(x), tz) for x in it["time"].split("–"))
                d = os.path.join(ROOT, "conference", w["page"]); p = os.path.join(d, "index.html")
                if os.path.exists(p):
                    h = open(p, encoding="utf-8").read()
                else:   # first build: start from the template session page, head rewritten for the workshop
                    t = next(x for x in EVENTS if x.detail == TEMPLATE_PAGE)
                    h = undistil(open(os.path.join(ROOT, "events-main", t.detail, "index.html"), encoding="utf-8").read())
                    h = h.replace(t.title, esc(w["title"])).replace("events-main/" + t.detail, "conference/" + w["page"])
                    desc = f"ACTLC 2027 workshop with {w['by']}, {t0.day} {t0:%B %Y}. {w['details']['question']}"
                    h = re.sub(r'<meta content="[^"]*" property="og:description"/>', lambda m: f'<meta content="{esc(desc)}" property="og:description"/>', h)
                    h = re.sub(r'<meta content="[^"]*" property="article:modified_time"/>\n?', "", h)
                    h = re.sub(r'<script class="yoast-schema-graph"[^>]*>.*?</script>\n?', "", h, flags=re.S)
                    os.makedirs(d, exist_ok=True)
                m = re.search(r'<div class="acx acx-detail', h)
                assert m, f"detail block not found in {p}"
                s, end = block_span(h, m.start())
                h = h[:s] + workshop_html(w, n, dn, t0, t1, c["hero"]["register"]) + h[end:]
                h = replace_jsonld(h, {"@context": "https://schema.org", "@type": "Event", "name": w["title"],
                                       "startDate": Ev.iso(t0), "endDate": Ev.iso(t1), "eventStatus": "https://schema.org/EventScheduled",
                                       "eventAttendanceMode": "https://schema.org/OfflineEventAttendanceMode",
                                       "location": {"@type": "Place", "name": "Abu Dhabi University, Abu Dhabi Campus",
                                                    "address": {"@type": "PostalAddress", "addressLocality": "Abu Dhabi", "addressCountry": "AE"}},
                                       "performer": [{"@type": "Person", "name": x[0]} for x in w["presenters"]] if w.get("presenters")
                                                    else {"@type": "Person", "name": w["by"].split(", ")[0]},
                                       "description": w["details"]["question"]}, "acx-event-jsonld")
                open(p, "w", encoding="utf-8").write(h)
                built.append(p)
    return built

def build_detail(e):
    d = os.path.join(ROOT, "events-main", e.detail); p = os.path.join(d, "index.html")
    h = open(p, encoding="utf-8").read() if os.path.exists(p) else new_page(e)
    os.makedirs(d, exist_ok=True)
    m = re.search(r'<div class="(?:ac-event-detail|acx acx-detail)"', h)
    assert m, f"detail block not found in {p}"
    s, end = block_span(h, m.start())
    h = h[:s] + detail_html(e) + h[end:]
    h = replace_jsonld(h, {"@context": "https://schema.org", **event_ld(e)}, "acx-event-jsonld")
    open(p, "w", encoding="utf-8").write(h)
    open(os.path.join(d, "event.ics"), "w", encoding="utf-8", newline="").write(ics(e))
    return p

if __name__ == "__main__":
    print("built", build_list())
    for e in EVENTS:
        if e.detail: print("built", build_detail(e))
    print("built", build_home())
    print("built", build_conference())
    for p in build_workshops(): print("built", p)
    print("built", build_resources())
    from search_index import build_index
    print("built %s (%d records)" % build_index(ROOT, EVENTS))
    for page in build_site(): print("site chrome", page)
    print("build stamp", stamp_build())
    print(f"{len(EVENTS)} events, {sum(not e.past for e in EVENTS)} upcoming, {sum(e.past for e in EVENTS)} past (as of {NOW:%Y-%m-%d %H:%M} UTC)")
