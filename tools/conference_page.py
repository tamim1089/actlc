"""The conference page: tools/conference.json + tools/conference_template.html -> conference/index.html.
   Styles, script, fonts and cropped portraits are in conference/assets/. Called from tools/build_events.py.
   New or changed photo: run tools/conference_photos.py first."""
import datetime as dt, hashlib, html, json, os, re
from search_index import slug as site_slug   # the same ids the site search links to (#p-prof-barry-o-mahony)

URL = "https://ac-tlc.org/conference/"


GLYPH = dict(calendar="e803", users="e95d", bolt="edbf", feather="ee6d", text="ef3e", gem="eea7", phone="eeee", article="eda9",
             user="ef52", **{"file-doc": "ee7a", "poll-h": "eefc", "user-avatar": "ef53", "user-badge": "ef54", "user-friends": "ef5a"})   # in assets/fonts/icons.woff2


def site_menu(ROOT):
    """The home page's own menu (same words, links, order and icons), as (laptop bar, phone menu) markup."""
    from home_mobile import esc, parse, squash
    h = open(os.path.join(ROOT, "index.html"), encoding="utf-8").read()
    i = h.index('<ul class="primary-menu'); ul = parse(h[i:h.index("</nav>", i)]).first("ul")
    def item(li):
        a = li.first("a"); kind = next(c[8:] for c in a.first("i").cls() if c.startswith("bb-icon-") and c != "bb-icon-l")
        href = a.attrs.get("href"); href = href and (href[href.index("#"):] if href.startswith("conference/") and "#" in href else "../" + href)
        return href, f'<i class="gl" aria-hidden="true">&#x{GLYPH[kind]};</i><span>{esc(squash(a.first("span").text()))}</span>'
    kids = lambda n, t: [k for k in n.kids if getattr(k, "tag", None) == t]
    bar, drawer = [], ['<li><a href="../index.html"><span>Home</span></a></li><li><a class="header-search-link" href="#"><i class="gl" aria-hidden="true">&#xef10;</i><span>Search</span></a></li>']
    for li in kids(ul, "li"):
        href, lab = item(li); sub = li.first("ul"); cur = ' aria-current="page"' if href == "../conference/index.html" else ""
        subs = "".join('<li><a href="%s">%s</a></li>' % item(x) for x in kids(sub, "li")) if sub else ""
        head = f'<a href="{href}"{cur}>{lab}</a>' if href else f'<button type="button">{lab}</button>'
        bar.append(f'<li class="{"has" if subs else ""}">{head}{f"<ul>{subs}</ul>" if subs else ""}</li>')
        if cur: continue                                   # already on this page: its links are the tab bar
        drawer.append(subs.replace("<span>All</span>", "<span>All members</span>") or f"<li>{head}</li>")   # no "Members" heading above it here
    assert len(bar) == 5, "the home page menu changed"
    drawer.append('<li><a href="../registration/index.html"><span>Create an account</span></a></li>')
    return "".join(bar), "".join(drawer)


def build_conference(ROOT):
    c = json.load(open(os.path.join(ROOT, "tools", "conference.json"), encoding="utf-8"))
    e = lambda s: html.escape(s or "", quote=True)
    slug = lambda n: re.sub(r"[^a-z0-9]+", "-", re.sub(r"\b(dr|prof|ms|mr)\b\.?|,.*", "", n.lower())).strip("-")
    REG = c["hero"]["register"]; MAIL = "info@ac-tlc.org"
    P = c["speakers"]["people"]; BY = {slug(p["name"]): p for p in P}
    line = lambda p: ", ".join(x for x in (p["role"], p["org"]) if x)

    N = len(P)
    # --- programme: which sessions each speaker is in, and one id per session
    DATES = ["2027-02-02", "2027-02-03"]; appear = {s: [] for s in BY}; sessions = []; W = {}
    def ws_people(w):
        if w.get("presenters"): return [slug(p[0]) for p in w["presenters"] if slug(p[0]) in BY]
        return [s for s in BY if BY[s]["name"].replace(".", "").split(",")[0].lower() in w["by"].replace(".", "").lower()]
    for d, day in enumerate(c["programme"]["days"]):
        for n, it in enumerate(day["items"]):
            a, b = it["time"].split("–"); sid = f"d{d+1}-{n}"; it["sid"] = sid
            s = dict(id=sid, day=d, date=DATES[d], a=a, b=b, t=it["title"], q=it["detail"], brk=it["break"]); sessions.append(s)
            for p in it.get("people", []):
                k = slug(p["name"]); assert k in BY, p["name"]
                appear[k].append(dict(day=d, time=f"{a} to {b}", t=it["title"], q=it["detail"], r="Moderator" if p.get("moderator") else ""))
            for j, w in enumerate(it.get("workshops", [])):
                wid = f"{sid}-w{j}"; w["wid"] = wid; w["who"] = ws_people(w); det = w["details"]
                W[wid] = dict(id=wid, t=w["title"], by=w["by"], who=w["who"], a=a, b=b, d=det, page=w.get("page", ""))
                sessions.append(dict(id=wid, day=d, date=DATES[d], a=a, b=b, t="Workshop", q=w["title"], brk=False, group=sid))
                for k in w["who"]: appear[k].append(dict(day=d, time=f"{a} to {b}", t="Workshop", q=w["title"], r="", w=wid))

    ICON = {"cash": '<rect x="2" y="6" width="20" height="12" rx="2"/><circle cx="12" cy="12" r="2.500"/><path d="M6 12h.010M18 12h.010"/>',
     "x": '<path d="m7 7 10 10M17 7 7 17"/>', "cal": '<rect x="4.5" y="6" width="15" height="13.5" rx="2"/><path d="M4.5 10.5h15M8.5 4v3.5M15.5 4v3.5"/>',
     "people": '<circle cx="9" cy="9" r="3.2"/><path d="M3.5 19c.3-3.3 2.5-5 5.5-5s5.2 1.7 5.5 5"/><path d="M15.5 6.2a3 3 0 0 1 0 5.7M17.5 14.3c1.8.7 2.8 2.3 3 4.7"/>',
     "tag": '<path d="M12.6 4.5h6.9v6.9l-8.1 8.1-6.9-6.9z"/><circle cx="16" cy="8" r="1.1"/>', "pin": '<path d="M12 20c4-4.300 6-7.400 6-10a6 6 0 0 0-12 0c0 2.600 2 5.700 6 10z"/><circle cx="12" cy="10" r="2.200"/>',
     "mail": '<rect x="4" y="6" width="16" height="12.5" rx="2"/><path d="m5 8.5 7 5 7-5"/>'}
    IN = '<svg class="inl" viewBox="0 0 24 24" aria-hidden="true"><path d="M4.98 3.5a2.5 2.5 0 1 1 0 5 2.500 2.500 0 0 1 0-5zM3 9.800h4V21H3zM9.500 9.800h3.800v1.600c.600-1 1.900-1.900 3.800-1.900 3.900 0 4.900 2.300 4.900 5.700V21h-4v-5.200c0-1.400-.300-2.900-2.100-2.900s-2.400 1.400-2.400 2.800V21h-4z"/></svg>'
    ic = lambda n: f'<svg class="ic" viewBox="0 0 24 24" aria-hidden="true">{ICON[n]}</svg>'
    img = lambda s, tag, w, h, extra="": f'<img src="assets/img/{s}-{tag}.webp" width="{w}" height="{h}" alt="" decoding="async"{extra}>'
    dash = lambda t: t.replace(" \u2014 ", ", ")
    DAYS = ["Tuesday 2 February", "Wednesday 3 February"]
    face = lambda k: f'<li><button class="face" type="button" data-s="{k}">{img(k,"head",168,168," loading=lazy")}<span><b>{e(BY[k]["name"])}</b>{e(BY[k]["org"])}</span></button></li>'
    ask = lambda t: t.split(": ")[-1] if t.endswith("?") else ""      # the question inside a session title

    # --- programme, set like a printed one: everything readable without opening anything
    T = {f"t{i}": dict(t=t["title"], p=t["points"]) for i, t in enumerate(c["themes"]["items"])}
    days, qs = [], []
    for d, day in enumerate(c["programme"]["days"]):
        rows = []
        for it in day["items"]:
            a, b = it["time"].split("\u2013"); sid = it["sid"]; at = f'id="{sid}" data-a="{DATES[d]}T{a}:00+04:00" data-b="{DATES[d]}T{b}:00+04:00"'
            when = f'<p class="when"><time datetime="{DATES[d]}T{a}+04:00">{a}</time><span class="vh"> to {b}</span></p>'
            if it["break"]:
                rows.append(f'<li class="brk" {at}>{when}<h4>{e(it["title"])}</h4></li>'); continue
            ppl = it.get("people", []); who = [slug(p["name"]) for p in ppl if not p.get("moderator")]; body = f'<h4>{e(it["title"])}</h4>'
            for p in ppl:
                if p.get("moderator"): body += f'<p class="mod">Moderator: <button type="button" data-s="{slug(p["name"])}">{e(p["name"])}</button></p>'
            if it["detail"]: body += f'<p class="topic">{e(dash(it["detail"]))}</p>'
            if who: body += '<ul class="faces">' + "".join(map(face, who)) + "</ul>"
            if it.get("workshops"):
                body += '<p>Four workshops run at the same time, 2.5 hours each.</p><ul class="opts">' + "".join(f'<li><button type="button" data-w="{w["wid"]}"><b>{e(w["title"])}</b><span>{e(w["by"])}</span></button></li>' for w in it["workshops"]) + "</ul>"
            elif "Best Practice" in it["title"]:
                body += '<p>Four tracks run at the same time.</p><ul class="opts" id="tracks">' + "".join(f'<li><button type="button" id="track-{int(k[1:])+1}" data-t="{k}"><b>{e(t["t"])}</b></button></li>' for k, t in T.items()) + "</ul>"
            rows.append(f'<li {at}>{when}<div>{body}</div></li>')
            if ask(it["detail"]):
                qs.append(f'<li class="qn"><a href="#{sid}"><b>{e(dash(ask(it["detail"])))}</b><span>{e(it["title"])}, {DAYS[d]} at {a}</span></a>' + '<ul class="row">' + "".join(f'<li><button type="button" data-s="{k}">{img(k, "card", 560, 700, " loading=lazy")}<span>{e(BY[k]["name"].split(",")[0])}</span></button></li>' for k in [slug(p["name"]) for p in ppl]) + "</ul></li>")
        days.append(f'<section class="day" id="acx-day-{d+1}" data-day="{d}" aria-labelledby="day{d}"><div class="dh"><h3 id="day{d}">{DAYS[d]}</h3></div><ol>{"".join(rows)}</ol></section>')

    cards = "".join(f'<li id="p-{site_slug(p["name"])}"><button class="card" type="button" data-s="{slug(p["name"])}">{img(slug(p["name"]),"card",560,700," loading=lazy")}<b>{e(p["name"])}</b><span>{e(line(p))}</span></button>' + (f'<a class="in" href="{e(p["linkedin"])}" target="_blank" rel="noopener">{IN}LinkedIn<span class="vh"> profile of {e(p["name"])}</span></a>' if p["linkedin"] else "") + '</li>' for p in P)
    INC = {"Regular Delegate": ("Delegate", "From any university or organisation outside the founding members", ["All sessions on both days", "Conference materials", "Networking events"], "Register as a delegate"),
           "Presenter": ("Presenter", "With an accepted proposal", ["All sessions on both days", "Conference materials", "Your presentation slot"], "Register as a presenter"),
           "Founding Member Delegate": ("Founding member", "From the sixth delegate on. The first five from each founding member attend free.", ["All sessions on both days", "Conference materials", "Networking events"], "Register as a member")}
    TICK = '<svg class="inl tick" viewBox="0 0 24 24" aria-hidden="true"><path d="m5 12.500 4.500 4.500L19 7"/></svg>'
    def pas(i, t):
        n, who, inc, cta = INC[t["name"]]; p = float(t["price"]); lis = "".join(f"<li>{TICK}{x}</li>" for x in inc)
        return (f'<li class="pass{" main" if i == 0 else ""}"><div><h3>{n}</h3><p>{who}</p><p class="amt"><span>USD</span> {t["price"]}</p><ul>{lis}</ul></div>'
                f'<div class="stub"><dl><div><dt>VAT 5%</dt><dd>USD {p*.05:.2f}</dd></div><div class="tot"><dt>You pay</dt><dd>USD {p*1.05:.2f}</dd></div><div><dt>Charged in dirhams</dt><dd>AED {p*1.05*3.6725:.2f}</dd></div></dl><a class="btn big" href="{e(REG)}" target="_blank" rel="noopener">{cta}</a></div></li>')
    fees = "".join(pas(i, t) for i, t in enumerate(c["fees"]["tiers"]))
    kd = {}
    for x in c["cfp"]["dates"]:
        day = dt.datetime.strptime(x["date"], "%d %B %Y").date()
        kd.setdefault(day, []).append(x["title"].replace(" (if applicable)", ", if requested").capitalize())
    dates = "".join(f'<li data-d="{k}"><time datetime="{k}"><b>{k.day}</b> {k:%B %Y}</time><p>{"<br>".join(e(t) for t in v)}</p></li>' for k, v in kd.items())
    team = "".join(f'<li{"" if slug(m["name"]) in BY else " id=p-" + site_slug(m["name"])}>{img(slug(m["name"]),"card",560,700," loading=lazy")}<b>{e(m["name"])}</b><span>{e(m["badge"].capitalize())}<br>{e(m["org"])}</span>' + (f'<a class="in" href="{e(m["linkedin"])}" target="_blank" rel="noopener">{IN}LinkedIn<span class="vh"> profile of {e(m["name"])}</span></a>' if m["linkedin"] else "") + '</li>' for m in c["committee"]["people"])
    logos = ""
    for l in c["logos"]:
        k = min(1.15, max(.5, (1.5 / (l["w"] / l["h"])) ** .5))
        logos += f'<li><img src="../{l["logo"]}" alt="{e(l["name"])}" width="{l["w"]}" height="{l["h"]}" style="--k:{k:.2f}" loading="lazy"></li>'

    MENU, DRAWER = site_menu(ROOT)
    NAV = [("programme", "Programme", "cal"), ("speakers", "Speakers", "people"), ("registration", "Fees", "tag"), ("venue", "Venue", "pin"), ("contact", "Contact", "mail")]
    data = dict(people={k: dict(n=p["name"], l=line(p), li=p["linkedin"], on=appear[k]) for k, p in BY.items()}, ws=W, tr=T, dates=DAYS)
    ver = lambda f: hashlib.sha1(open(os.path.join(ROOT, "conference/assets", f), "rb").read()).hexdigest()[:10]
    DESC = f"ACTLC Conference 2027 at Abu Dhabi University, 2–3 February 2027. {N} speakers on agency, future readiness and purpose in higher education. See the programme and register."
    LD = {"@context": "https://schema.org", "@type": "EducationEvent", "name": "Learning for Impact: ACTLC Conference 2027", "startDate": "2027-02-02T09:00:00+04:00", "endDate": "2027-02-03T17:00:00+04:00",
          "eventStatus": "https://schema.org/EventScheduled", "eventAttendanceMode": "https://schema.org/OfflineEventAttendanceMode", "description": DESC, "url": URL, "image": URL + "assets/img/share.jpg",
          "location": {"@type": "Place", "name": "Abu Dhabi University, Abu Dhabi Campus", "address": {"@type": "PostalAddress", "streetAddress": "Khalifa City", "addressLocality": "Abu Dhabi", "addressCountry": "AE"}},
          "organizer": {"@type": "Organization", "name": "Arab Teaching and Learning Consortium", "url": "https://ac-tlc.org/"}, "performer": [{"@type": "Person", "name": p["name"]} for p in P],
          "offers": [{"@type": "Offer", "name": x["name"], "price": x["price"], "priceCurrency": "USD", "url": REG} for x in c["fees"]["tiers"]]}
    js = lambda o: json.dumps(o, ensure_ascii=False).replace("</", "<\\/")
    t = open(os.path.join(ROOT, "tools", "conference_template.html"), encoding="utf-8").read()
    for k, v in dict(REG=e(REG), MAIL=MAIL, ABOUT=e(c["about"]["body"][0].split(" \u2014 ")[0] + "."), QUESTIONS="".join(qs), DAYS="".join(days), CARDS=cards, N=str(N), FEES=fees, DATES=dates, TEAM=team, LOGOS=logos,
        TOP="".join(f'<a href="#{i}">{l}</a>' for i, l, _ in NAV), TABS="".join(f'<a href="#{i}">{ic(k)}<span>{l}</span></a>' for i, l, k in NAV), X=ic("x"), I_DATE=ic("cal"), I_PLACE=ic("pin"), I_FEE=ic("cash"), DATA=js(data), DESC=e(DESC), URL=URL, LD=js(LD), MENU=MENU, DRAWER=DRAWER, V_SITE=ver("../../actlc-assets/site.css"), V_SEARCH=ver("../../actlc-assets/search.js"), V_INDEX=ver("../../actlc-assets/search-index.json"), V_CSS=ver("style.css"), V_JS=ver("app.js")).items():
        assert "{{%s}}" % k in t, k; t = t.replace("{{%s}}" % k, v)
    assert "{{" not in t, re.findall(r"\{\{\w+", t)
    out = os.path.join(ROOT, "conference", "index.html")
    open(out, "w", encoding="utf-8").write(t)
    return out
