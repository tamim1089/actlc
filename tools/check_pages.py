#!/usr/bin/env python3
"""Browser checks for the ACTLC pages we generate or restyle. Needs a local server:
     python3 -m http.server 8899 &
     python3 tools/check_pages.py [--only layout,states,tz,motion,header,footer,panel,home,font,resources,search,board,fresh] [--shots DIR]
   Prints CHECKS_PASSED only when every selected check passes."""
import argparse, datetime as dt, os, sys
from playwright.sync_api import sync_playwright
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from build_events import EVENTS as ALL_EVENTS, NOW

ap = argparse.ArgumentParser(); ap.add_argument("--only", default=""); ap.add_argument("--shots")
A = ap.parse_args(); ONLY = set(filter(None, A.only.split(",")))
run = lambda s: not ONLY or s in ONLY

BASE = "http://localhost:8899"
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EVENTS = {"list": "/events/index.html",
          "designing": "/events-main/designing-ai-ready-graduates/index.html",
          "teaching": "/events-main/teaching-the-learner-not-the-label/index.html"}
CHROME = {"home": "/index.html", **EVENTS}   # the conference page has its own design: tools/check_conference.py
VIEWPORTS = [(1920, 1080), (1280, 800), (390, 844)]
UAE = dt.timezone(dt.timedelta(hours=4))
TODAY = NOW.astimezone(UAE)                       # the clock the pages were built at; time checks follow the data
UP = sorted((e for e in ALL_EVENTS if not e.past), key=lambda e: e.s)
N_PAST = sum(e.past for e in ALL_EVENTS)
DET = next(e for e in UP if e.detail)            # next session that has its own page
DET_PATH = f"/events-main/{DET.detail}/index.html"
fails = []

def check(cond, msg):
    print(("  ok   " if cond else "  FAIL ") + msg)
    if not cond: fails.append(msg)

CONTRAST = r"""(sel) => {
  document.documentElement.classList.remove("acx-rv");  // measure revealed content, not mid-fade
 document.getAnimations().forEach(a => { try { a.finish(); } catch (e) {} });   // measure the page at rest
 const rgba = c => { const m = c.match(/[\d.]+/g).map(Number); return [m[0], m[1], m[2], m[3] === undefined ? 1 : m[3]] };
 const lum = m => { const f = v => { v/=255; return v<=.03928? v/12.92 : Math.pow((v+.055)/1.055,2.4) };
   return .2126*f(m[0]) + .7152*f(m[1]) + .0722*f(m[2]) };
 const bg = el => { for (let e=el; e; e=e.parentElement){ const c=getComputedStyle(e).backgroundColor; const a=(c.match(/[\d.]+/g)||[])[3];
   if (c!=='rgba(0, 0, 0, 0)' && (a===undefined||+a>0.5)) return c } return 'rgb(255,255,255)' };
 const out=[];
 document.querySelectorAll(sel).forEach(el => {
   if (!el.getClientRects().length || (!el.offsetParent && getComputedStyle(el).position!=='fixed')) return;
   if (![...el.childNodes].some(n=>n.nodeType===3 && n.textContent.trim())) return;
   // blend semi-transparent text (and faded ancestors) over its real background before measuring
   const cs=getComputedStyle(el), B=rgba(bg(el)), F=rgba(cs.color);
   let a=F[3]; for (let e=el; e; e=e.parentElement) a*=+getComputedStyle(e).opacity;
   const mix=[0,1,2].map(i => a*F[i] + (1-a)*B[i]);
   const L1=lum(mix), L2=lum(B);
   const r=(Math.max(L1,L2)+.05)/(Math.min(L1,L2)+.05), px=parseFloat(cs.fontSize), w=+cs.fontWeight;
   out.push({t:el.textContent.trim().slice(0,28), cls:String(el.className), r:+r.toFixed(2), need:(px>=24||(px>=18.66&&w>=700))?3:4.5});
 }); return out.filter(c => c.r < c.need) }"""

def page(b, path, w=1280, h=900, tz="Asia/Dubai", at=TODAY, **ctx):
    c = b.new_context(viewport={"width": w, "height": h}, timezone_id=tz, **ctx)
    pg = c.new_page(); pg.clock.install(time=at); pg.goto(BASE + path, wait_until="load"); return pg

with sync_playwright() as p:
    b = p.chromium.launch()

    if run("layout"):
        print("\n== Layout, targets, type size, contrast ==")
        for name, path in EVENTS.items():
            for w, h in VIEWPORTS:
                pg = page(b, path, w, h); tag = f"{name} @{w}"
                sw = pg.evaluate("document.documentElement.scrollWidth"); check(sw <= w, f"{tag}: no horizontal scroll ({sw}px)")
                small = pg.evaluate("""() => [...document.querySelectorAll('.acx .acx-btn, .acx .acx-tab, .acx .acx-back, .acx .acx-ended')]
                     .filter(e => e.offsetParent || getComputedStyle(e).position==='fixed').map(e => [e.textContent.trim().slice(0,20), Math.round(e.getBoundingClientRect().height)]).filter(x => x[1] < 44)""")
                check(not small, f"{tag}: controls >= 44px tall {small or ''}")
                body = pg.evaluate("parseFloat(getComputedStyle(document.querySelector('.acx-list-root, .acx-detail')).fontSize)")
                check(body >= 17, f"{tag}: base text {body}px (>= 17)")
                bad = [c for c in pg.evaluate(CONTRAST, ".acx-list-root *, .acx-detail *") if "acx-d" not in c["cls"].split()]
                check(not bad, f"{tag}: WCAG contrast {[(c['t'], c['r']) for c in bad] or ''}")
                if name == "list":
                    gap = pg.evaluate("""() => Math.min(...[...document.querySelectorAll('#acx-panel-up .acx-ev')].map(li => {
                        const d = li.querySelector('.acx-date'), b = li.querySelector('.acx-body');
                        const right = Math.max(...[...d.children].map(c => c.getBoundingClientRect().right));
                        const db = d.getBoundingClientRect(), bb = b.getBoundingClientRect();
                        return bb.top >= db.bottom - 1 ? 99 : bb.left - right }))""")
                    check(gap >= 12, f"{tag}: date never touches the title (min gap {round(gap)}px)")
                    off = pg.evaluate("Math.abs(document.querySelector('.entry-title').getBoundingClientRect().left - document.querySelector('.acx-list-root').getBoundingClientRect().left)")
                    check(off <= 1, f"{tag}: heading aligned with list ({round(off)}px)")
                if A.shots: pg.screenshot(path=f"{A.shots}/{name}-{w}.png", full_page=True)
                pg.context.close()

    if run("panel"):
        print("\n== Session panel: compact and complete ==")
        for name in ("designing", "teaching"):
            ev = next(e for e in ALL_EVENTS if e.detail and EVENTS[name].endswith(f"/{e.detail}/index.html"))
            pg = page(b, EVENTS[name], 1920, 1080, at=ev.s - dt.timedelta(days=6))   # the panel as a visitor sees it before the session
            hgt = pg.evaluate("Math.round(document.querySelector('.acx-when').getBoundingClientRect().height)")
            check(hgt <= 300, f"{name}: date/time panel is compact ({hgt}px tall at 1920, limit 300)")
            txt = pg.inner_text(".acx-when")
            need = ["UAE time (GMT+4)", "Online", "Register", "Add to Calendar", "Starts in", "Saudi Arabia", "Lebanon", "Morocco"]
            missing = [n for n in need if n not in txt]
            check(not missing, f"{name}: every detail still present {missing or ''}")
            hrefs = pg.evaluate("[...document.querySelectorAll('.acx-when a')].map(a=>a.getAttribute('href'))")
            check(any(h.startswith("mailto:") for h in hrefs) and "event.ics" in hrefs, f"{name}: Register (mailto) and .ics present")
            check(pg.evaluate("document.querySelectorAll('.acx-when li, .acx-when details').length") == 0, f"{name}: member times are plain text (no pills, no dropdown)")
            pg.context.close()

    if run("states"):
        print("\n== Time states (fake clock) ==")
        at = lambda s: dt.datetime.fromisoformat(s)
        pg = page(b, EVENTS["list"])
        check(not pg.query_selector(".acx-tabs") and pg.is_visible("#past .acx-ev"), "list: no tabs; past webinars are visible below upcoming")
        n = pg.evaluate("[document.querySelectorAll('#acx-panel-up .acx-ev').length, +document.querySelector('[data-count=\"past\"]').textContent]")
        check(sum(n) == 21 and n[1] == pg.evaluate("document.querySelectorAll('#past .acx-ev').length"), f"list: all 21 webinars listed, past count matches its rows {n}")
        old = pg.evaluate("['5678','5683','5686','5697','5695','5702','5704','6727','5706','5708','5710','5712'].filter(i => document.querySelector('#past #ev-' + i)).length")
        check(old == 12, f"list: the 12 earlier webinars are back under Past ({old}/12)")
        yrs = pg.evaluate("[...document.querySelectorAll('#past .acx-w')].map(e => e.textContent.trim())")
        check(yrs and all(len(y) == 4 and y.isdigit() for y in yrs), f"list: past rows show the year {sorted(set(yrs))}")
        pg.context.close()
        u0 = UP[0]
        pg = page(b, EVENTS["list"], at=u0.e + dt.timedelta(hours=1))
        n_up = pg.evaluate("document.querySelectorAll('#acx-panel-up .acx-ev').length"); n_past = pg.inner_text('[data-count="past"]')
        check(n_up == len(UP) - 1 and n_past == str(N_PAST + 1), f"list: after '{u0.title[:30]}' ends it moves to Past ({n_up}/{n_past})")
        check(pg.inner_text(f"#ev-{u0.id} .acx-w") == str(u0.s.year), "list: a row moved to Past shows its year")
        check(pg.evaluate("document.querySelector('#past .acx-ev').id") == f"ev-{u0.id}", "list: newest past event first")
        check(pg.evaluate("document.querySelectorAll('#past .acx-title a[href^=mailto]').length") == 0, "list: ended mailto titles are no longer links")
        pg.context.close()
        pg = page(b, EVENTS["list"], at=u0.s + dt.timedelta(minutes=30))
        check(pg.is_visible(f"#ev-{u0.id} .acx-live"), f"list: 'Live now' during '{u0.title[:30]}'"); pg.context.close()
        pg = page(b, EVENTS["list"], at=UP[-1].e + dt.timedelta(days=1))
        check(pg.is_visible("#acx-panel-up .acx-empty"), "list: empty state when nothing is upcoming"); pg.context.close()
        pg = page(b, DET_PATH, at=DET.s - dt.timedelta(days=6))
        check(pg.inner_text(".acx-status") == "Starts in 6 days", f"detail: '{pg.inner_text('.acx-status')}'"); pg.context.close()
        pg = page(b, DET_PATH, at=DET.s + dt.timedelta(minutes=30))
        check(pg.inner_text(".acx-status") == "Live now", "detail: live state"); pg.context.close()
        pg = page(b, DET_PATH, 390, 844, at=DET.e + dt.timedelta(hours=16))
        check(pg.inner_text(".acx-status") == "Ended", "detail: ended status")
        check(pg.is_visible(".acx-ended-note") and not pg.is_visible(".acx-bar") and not pg.is_visible(".acx-actions"), "detail: ended note shown, Register hidden (mobile bar too)")
        pg.context.close()

    if run("tz"):
        print("\n== Visitor timezone ==")
        for tz, cc in [("Africa/Cairo", "eg"), ("Asia/Dubai", "ae"), ("Africa/Casablanca", "ma")]:  # cc kept for readability
            pg = page(b, EVENTS["designing"], tz=tz)
            yt = pg.evaluate("(e => e.hidden ? '' : e.textContent)(document.querySelector('.acx-yourtime'))")
            want = {"Africa/Cairo": "Your time: 15:30 – 17:00 · Cairo", "Asia/Dubai": "", "Africa/Casablanca": "Your time: 12:30 – 14:00 · Casablanca"}[tz]
            if tz == "Africa/Casablanca" and yt.startswith("Your time: 13:30"): want = yt   # browser with pre-2026c tz data
            check(yt == want, f"detail: your-time line for {tz} ('{yt}')"); pg.context.close()
        pg = page(b, EVENTS["designing"], tz="America/New_York")
        yt = pg.inner_text(".acx-yourtime"); check(yt == "Your time: 08:30 – 10:00 · New York", f"detail: New York visitor sees own time ('{yt}')")
        el = " · ".join(pg.inner_text(".acx-elsewhere").split("\n")); check(el == "15:30 in Saudi Arabia, Bahrain, Lebanon and Egypt · 12:30 in Morocco", f"detail: member times grouped, Morocco 12:30 from tzdata 2026c ('{el}')")
        pg.context.close()

    if run("home"):
        print("\n== Homepage upcoming list ==")
        pg = page(b, CHROME["home"], 1920, 1080)
        ids = pg.evaluate("[...document.querySelectorAll('.acx-home-root .acx-ev')].map(e=>e.id)")
        check(ids == [f"ev-{e.id}" for e in UP[:3]], f"home: next three sessions {ids}")
        check("24" not in pg.inner_text(".acx-home-root .acx-d") if pg.query_selector(".acx-home-root .acx-d") else False, "home: stale '24 September' date gone")
        pg.context.close()
        pg = page(b, CHROME["home"], 1920, 1080, at=UP[0].e + dt.timedelta(hours=1))
        ids = pg.evaluate("[...document.querySelectorAll('.acx-home-root .acx-ev')].map(e=>e.id)")
        check(ids == [f"ev-{e.id}" for e in UP[1:4]], f"home: ended session drops off by itself {ids}")
        pg.context.close()

    if run("header"):
        print("\n== Header: refined, not broken ==")
        for name, path in CHROME.items():
            pg = page(b, path, 1920, 1080)
            bad = pg.evaluate(CONTRAST, "#primary-menu > li > a span, .bb-header-buttons .button")
            check(not bad, f"{name}: header text contrast {[(c['t'], c['r']) for c in bad] or ''}")
            fs = pg.evaluate("getComputedStyle(document.querySelector('#primary-menu > li > a')).fontSize")
            check(fs == "15px", f"{name}: menu labels 15px ({fs})")
            ev = pg.evaluate("""() => { const a=[...document.querySelectorAll('#primary-menu a')].find(a=>a.textContent.trim()==='Events'); return a && new URL(a.href).pathname }""")
            check(ev == "/events/index.html", f"{name}: Events menu opens the list ({ev})")
            pg.hover("#primary-menu > li.menu-item-has-children > a")
            check(pg.is_visible("#primary-menu > li.menu-item-has-children .bb-sub-menu"), f"{name}: dropdown still opens on hover")
            hh = pg.evaluate("Math.round(document.querySelector('#masthead').getBoundingClientRect().height)")
            check(60 <= hh <= 90, f"{name}: header height unchanged range ({hh}px)")
            if A.shots and name in ("list", "home"):
                pg.screenshot(path=f"{A.shots}/header-{name}.png", clip={"x": 0, "y": 0, "width": 1920, "height": 380})
            pg.context.close()
        pg = page(b, CHROME["list"], 390, 844)
        check(pg.is_visible(".acx-m-tabs") and pg.is_visible(".acx-m-more-open") and not pg.is_visible("#masthead"),
              "phone: the tab bar (with More) replaces the theme header and its menu button"); pg.context.close()
        pg = page(b, CHROME["list"], 790, 900, has_touch=True, is_mobile=True)   # theme panel width range, between phone layer and desktop
        pg.tap(".bb-left-panel-mobile"); pg.wait_for_timeout(500)
        vis = pg.evaluate("(r => Math.round(r.height))(document.querySelector('.bb-mobile-panel-wrapper').getBoundingClientRect())")
        shown = pg.evaluate("[...document.querySelectorAll('.side-panel-menu > li > a')].filter(a => a.offsetParent && a.getBoundingClientRect().bottom <= innerHeight).map(a => a.textContent.trim())")
        check(vis >= 800 and "Conference" in shown, f"790px: the theme menu panel is full height and shows its links ({vis}px, {shown})"); pg.context.close()

    if run("footer"):
        print("\n== Footer on every page ==")
        for name, path in CHROME.items():
            for w in (1920, 390):
                pg = page(b, path, w, 900)
                f = pg.query_selector(".acx-footer")
                check(f is not None, f"{name} @{w}: Apple-style footer present")
                if not f: pg.context.close(); continue
                hrefs = pg.evaluate("[...document.querySelectorAll('.acx-footer a')].map(a=>a.getAttribute('href'))")
                check("mailto:info@ac-tlc.org" in hrefs and "tel:+97143487445" in hrefs, f"{name} @{w}: tappable email and phone")
                check(not [h for h in hrefs if h in ("#", "") or "email-protection" in h], f"{name} @{w}: no dead links in footer")
                check(pg.evaluate("document.querySelector('.acx-foot-brand img').alt.length > 0"), f"{name} @{w}: logo has alt text")
                if w == 390:   # phones: the top bar carries the logo, so the footer drops it
                    check(not pg.is_visible(".acx-foot-brand img") and pg.is_visible(".acx-m-logo img"), f"{name} @390: logo in the top bar, not repeated in the footer")
                else:
                    pg.locator(".acx-foot-brand img").scroll_into_view_if_needed(); pg.wait_for_timeout(500)
                    check(pg.evaluate("(i => i.complete && i.naturalWidth > 0)(document.querySelector('.acx-foot-brand img'))"), f"{name} @{w}: footer logo actually loads")
                bad = pg.evaluate(CONTRAST, ".acx-footer *"); check(not bad, f"{name} @{w}: footer contrast {[(c['t'], c['r']) for c in bad] or ''}")
                if w == 390:
                    small = pg.evaluate("[...document.querySelectorAll('.acx-footer a')].filter(a=>a.offsetParent && a.getBoundingClientRect().height<44).length")
                    check(small == 0, f"{name} @390: footer links >= 44px tall ({small} smaller)")
                if A.shots and name == "list": f.screenshot(path=f"{A.shots}/footer-{w}.png")
                pg.context.close()

    if run("font"):
        print("\n== Inter served from the site ==")
        for name, path in CHROME.items():
            pg = page(b, path, 1280, 800); pg.wait_for_timeout(400)
            ok = pg.evaluate("[...document.fonts].some(f => f.family.replace(/\"/g,'') === 'Inter' && f.status === 'loaded')")
            check(ok, f"{name}: local Inter webfont loaded"); pg.context.close()

    if run("motion"):
        print("\n== Reduced motion ==")
        pg = page(b, EVENTS["list"], reduced_motion="reduce")
        check(pg.evaluate("getComputedStyle(document.querySelector('.acx .acx-btn')).transitionDuration") == "0s", "reduced motion: no transitions")
        check(pg.evaluate("getComputedStyle(document.querySelector('.acx .acx-ev')).animationName") == "none", "reduced motion: no entrance animation")
        pg.context.close()
        pg = page(b, EVENTS["list"])
        check(pg.evaluate("getComputedStyle(document.querySelector('.acx .acx-ev')).animationName") == "acx-rise", "motion: list rows rise in")
        pg.hover("#menu-item-5079 > a")
        check(pg.evaluate("getComputedStyle(document.querySelector('#menu-item-5079 .bb-sub-menu')).animationName") == "acx-menu", "motion: dropdown pops open")
        check(pg.evaluate("getComputedStyle(document.querySelector('#menu-item-5079 .ab-submenu')).backgroundColor") == "rgba(0, 0, 0, 0)", "dropdown: no second background behind the menu")
        pg.context.close()
    if run("resources"):
        print("\n== Resources ==")
        R = "/resources/index.html"
        for w, h in VIEWPORTS:
            pg = page(b, R, w, h); tag = f"resources @{w}"
            sw = pg.evaluate("document.documentElement.scrollWidth"); check(sw <= w, f"{tag}: no horizontal scroll ({sw}px)")
            low = pg.evaluate(CONTRAST, ".acx-res-root *"); check(not low, f"{tag}: text contrast {low[:3]}")
            split = pg.evaluate("[...document.querySelectorAll('.acx-res-src a')].filter(e => e.getClientRects().length > 1).length")
            check(split == 0, f"{tag}: DOIs never split across lines ({split})")
            pg.context.close()
        pg = page(b, R)
        docs = pg.evaluate("[...document.querySelectorAll('.acx-res')].map(li => [li.querySelector('.acx-title a').getAttribute('href'), li.querySelector('.acx-res-thumb img').naturalWidth > 0])")
        check(len(docs) == 4 and all(ok for _, ok in docs), f"resources: 4 documents, each with its first page shown {docs}")
        codes = [pg.request.get(BASE + "/resources/" + href).status for href, _ in docs]
        types = [pg.request.get(BASE + "/resources/" + href).headers.get("content-type") for href, _ in docs]
        check(codes == [200] * 4 and all(t == "application/pdf" for t in types), f"resources: every PDF is served {codes} {set(types)}")
        heads = pg.evaluate("[...document.querySelectorAll('.acx-res-group > .acx-h2')].map(e => e.textContent)")
        check(heads == ["American University of Bahrain", "American University of Sharjah"], f"resources: grouped by university {heads}")
        check(pg.evaluate("document.querySelector('#primary-menu > li.current-menu-item a span').textContent") == "Resources", "resources: menu marks Resources as the current page")
        check(pg.evaluate("!document.querySelector('form[action*=\"wp-login\"], #loginform')"), "resources: no dead WordPress login form")
        pg.context.close()
    if run("search"):
        print("\n== Site search ==")
        pg = page(b, EVENTS["list"], 1440, 900); reqs = []
        pg.on("request", lambda r: reqs.append(r.url))
        pg.wait_for_timeout(300)
        check(not any("search-index" in u for u in reqs), "search: index is not loaded until someone goes to search")
        pg.click(".header-search-link >> visible=true"); pg.wait_for_selector(".acx-sd[open]")
        check(pg.evaluate("document.activeElement.classList.contains('acx-sd-q')"), "search: the search button opens the panel with the cursor in the box")
        pg.wait_for_function("acxSearch.engine()")
        def top(q):
            return pg.evaluate("""(q) => { const r = acxSearch.engine().search(q); return r ? r.list.slice(0, 3).map(d => [d.t, d.u]) : []; }""", q)
        for q, want in [("barry", "Prof. Barry O'Mahony"), ("bary", "Prof. Barry O'Mahony"), ("omahony", "Prof. Barry O'Mahony"),
                        ("ghasan aouad", "Prof. Ghassan Aouad"), ("deadline", "Proposal Submission Deadline"), ("gamification", "Gamification in the University Classroom")]:
            r = top(q); check(r and r[0][0] == want, f"search: '{q}' finds {want} first ({r[0][0] if r else None})")
        r = top("maria"); check(r and "de Fez Laso" in pg.evaluate("(q) => acxSearch.engine().search(q).list[0].s", "maria"), "search: 'maria' (no accent) finds Prof. María del Mar de Fez Laso")
        r = top("toolkit dashboard"); check(r and r[0][1].endswith(".pdf#page=20"), f"search: words inside a PDF open that PDF at the right page ({r[0][1] if r else None})")
        speed = pg.evaluate("""() => { const e = acxSearch.engine(), qs = ['a', 'as', 'ass', 'asse', 'asses', 'assess', 'assessm', 'assessment', 'assessment rei', 'bary', 'zzzz'];
            const t0 = performance.now(); for (let i = 0; i < 20; i++) qs.forEach(q => e.search(q)); return (performance.now() - t0) / (20 * qs.length); }""")
        check(speed < 5, f"search: under 5 ms per keystroke ({speed:.3f} ms)")
        pg.keyboard.type("assessment"); pg.wait_for_timeout(100)
        n = pg.evaluate("document.querySelectorAll('.acx-sd-r').length"); check(n >= 5, f"search: results appear as you type ({n})")
        pg.keyboard.press("ArrowDown")
        check(pg.evaluate("document.querySelector('.acx-sd-q').getAttribute('aria-activedescendant')") == "acx-sd-o1", "search: arrow keys move through results")
        low = pg.evaluate(CONTRAST, ".acx-sd *"); check(not low, f"search: text contrast {low[:3]}")
        pg.keyboard.press("Escape"); check(not pg.is_visible(".acx-sd"), "search: Esc closes the panel")
        pg.keyboard.press("/"); pg.wait_for_selector(".acx-sd[open]"); pg.keyboard.press("Control+a"); pg.keyboard.type("barry"); pg.wait_for_timeout(100)
        pg.keyboard.press("Enter"); pg.wait_for_load_state("load"); pg.wait_for_timeout(600)
        check(pg.url.endswith("/conference/index.html#p-prof-barry-o-mahony"), f"search: '/' opens search, Enter goes to the result ({pg.url.split('8899')[-1]})")
        IN_VIEW = "(t => t && t.getBoundingClientRect().top >= (document.getElementById('masthead') || document.getElementById('bar')).getBoundingClientRect().bottom && t.getBoundingClientRect().top < innerHeight / 2)(document.querySelector(':target'))"
        try: pg.wait_for_function(IN_VIEW, timeout=3000); ok = True
        except Exception: ok = False
        tgt = pg.evaluate("(t => t && [Math.round(t.getBoundingClientRect().top), innerHeight])(document.querySelector(':target'))")
        check(ok, f"search: the result settles in the top half of the screen, below the sticky header [top, height] = {tgt}")
        check(not any("ac-tlc.org/?s=" in u or "admin-ajax" in u for u in reqs), "search: nothing is sent to the WordPress site")
        pg.context.close()
        pg = page(b, CHROME["home"], 390, 844, has_touch=True, is_mobile=True)
        pg.tap(".header-search-link >> visible=true"); pg.wait_for_selector(".acx-sd[open]"); pg.wait_for_function("acxSearch.engine()")
        pg.keyboard.type("assessment"); pg.wait_for_timeout(100)
        box = pg.evaluate("(r => [r.width, r.height])(document.querySelector('.acx-sd').getBoundingClientRect())")
        check(box == [390, 844] and pg.evaluate("document.documentElement.scrollWidth") <= 390, f"search @390: full-screen panel, no sideways scroll {box}")
        check(pg.evaluate("parseFloat(getComputedStyle(document.querySelector('.acx-sd-q')).fontSize)") >= 16, "search @390: box text 16px or more, so iOS does not zoom")
        pg.context.close()
    if run("board"):
        print("\n== Home board, Conference menu ==")
        pg = page(b, CHROME["home"], 1280, 900)
        rows = pg.evaluate("""() => { const h = [...document.querySelectorAll('h2,h3,h4')].find(e => e.textContent.includes('The Board of Directors'));
            let s = h; while (s && !s.querySelector('.e-con.e-child .elementor-image-box-title, .e-con-full .elementor-image-box-title')) s = s.parentElement;
            return [...s.querySelectorAll('.e-con.e-child')].filter(r => r.querySelector('.elementor-image-box-title'))
              .map(r => [...r.querySelectorAll('.elementor-image-box-title')].map(t => t.textContent.trim())) }""")
        check(rows and any("Narimane" in n for n in rows[0]) and not any("Nina" in n for n in rows[0]), f"home: Dr. Narimane Hadj-Hamou in the board's top row, Dr. Nina in the second {rows}")
        everywhere = [open(os.path.join(ROOT, f), encoding="utf-8").read() for f in ("index.html", "conference/index.html", "actlc-assets/search-index.json", "tools/conference.json", "tools/events.json")]
        check(not any("sofia" in t.lower() for t in everywhere) and "Narimane" in everywhere[0], "Ms. Sofia A. Adan is gone (and the positive control 'Narimane' is found)")
        for label, anchor in [("Speakers", "speakers"), ("Registration", "registration"), ("Conference Themes", "tracks"), ("Sponsorship Opportunities", "sponsorship"), ("Contact Us", "contact")]:
            pg.goto(BASE + CHROME["home"]); pg.hover("#primary-menu > li:has(> a > span:text-is('Conference'))")
            pg.click(f"#primary-menu a:has(> span:text-is('{label}'))"); pg.wait_for_load_state("load")
            try: pg.wait_for_function("(t => t && t.getBoundingClientRect().top >= 0 && t.getBoundingClientRect().top < innerHeight / 2)(document.querySelector(':target'))", timeout=4000); ok = True
            except Exception: ok = False
            check(pg.url.endswith(f"/conference/index.html#{anchor}") and ok, f"menu: Conference > {label} opens its section ({pg.url.split('8899')[-1]})")
        pg.context.close()

    if run("fresh"):
        print("\n== Old copies refresh themselves ==")
        live = {"v": None}
        def serve(route):
            if live["v"] is None: route.continue_()
            else: route.fulfill(status=200, content_type="application/json", body='{"v": "%s"}' % live["v"])
        for path in (CHROME["home"], EVENTS["list"]):
            c = b.new_context(viewport={"width": 390, "height": 844}); pg = c.new_page(); navs = []
            pg.on("framenavigated", lambda f: f == pg.main_frame and navs.append(f.url)); pg.route("**/version.json*", serve)
            live["v"] = None; pg.goto(BASE + path, wait_until="load"); pg.wait_for_timeout(500)
            check(len(navs) == 1, f"fresh {path}: same build, no reload ({len(navs)} loads)")
            live["v"] = "newbuild1"
            pg.evaluate("document.dispatchEvent(new Event('visibilitychange'))"); pg.wait_for_timeout(800); pg.wait_for_load_state("load")
            pg.evaluate("document.dispatchEvent(new Event('visibilitychange'))"); pg.wait_for_timeout(800)
            check(len(navs) == 2, f"fresh {path}: new build on the server -> exactly one reload when the tab comes back ({len(navs)} loads)")
            c.close()
        heads = open(os.path.join(ROOT, "_headers")).read()
        check("Cache-Control: no-cache" in heads, "fresh: _headers asks every browser to re-check every file")

    b.close()

print(f"\n{len(fails)} failure(s)")
print("CHECKS_PASSED" if not fails else "CHECKS_FAILED")
sys.exit(1 if fails else 0)
