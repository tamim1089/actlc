#!/usr/bin/env python3
"""Browser checks for the conference page, on a laptop and a phone. Prints CONFERENCE_OK on success.
   Serve the site first:  python3 -m http.server 8899     Usage: python3 tools/check_conference.py [--base http://localhost:8899] [--shots DIR]"""
import argparse, json, os, re, sys
from playwright.sync_api import sync_playwright
ap = argparse.ArgumentParser(); ap.add_argument("--base", default="http://localhost:8899"); ap.add_argument("--shots"); A = ap.parse_args()
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); C = A.base + "/conference/index.html"; bad = []
c = json.load(open(os.path.join(ROOT, "tools/conference.json"), encoding="utf-8"))
def check(ok, msg):
    print(("ok    " if ok else "FAIL  ") + msg)
    if not ok: bad.append(msg)
links = set(re.findall(r'conference/index\.html#([^"\\]+)', open(os.path.join(ROOT, "actlc-assets/search-index.json"), encoding="utf-8").read()))
for d, _, fs in os.walk(ROOT):
    if "/.git" in d or "node_modules" in d: continue
    for f in fs:
        if f.endswith(".html"): links |= set(re.findall(r'conference/index\.html#([\w-]+)"', open(os.path.join(d, f), encoding="utf-8", errors="ignore").read()))
links |= {"overview", "about", "tracks", "programme", "speakers", "call-for-papers", "registration", "members", "contact", "sponsorship"}
with sync_playwright() as pw:
    b = pw.chromium.launch()
    for w, h in ((1440, 900), (390, 844)):
        cx = b.new_context(viewport={"width": w, "height": h}, has_touch=w < 900); p = cx.new_page(); errs, miss = [], []
        p.on("pageerror", lambda x: errs.append(str(x))); p.on("response", lambda r: miss.append(r.url) if r.status >= 400 and A.base in r.url else None)
        p.goto(C); p.wait_for_timeout(500)
        ids = set(p.evaluate("[...document.querySelectorAll('[id]')].map(e => e.id)")); dup = p.evaluate("(a => a.filter((x, i) => a.indexOf(x) !== i))([...document.querySelectorAll('[id]')].map(e => e.id))")
        check(not links - ids and not dup, f"{w}: all {len(links)} addresses other pages and the search link to exist, none twice {sorted(links - ids)[:5]} {dup[:3]}")
        p.evaluate("async () => { document.documentElement.style.scrollBehavior='auto'; document.querySelector('#cards').classList.add('all'); for (let y = 0; y < document.body.scrollHeight; y += 500) { scrollTo(0, y); await new Promise(r => setTimeout(r, 40)); } }"); p.wait_for_timeout(500)
        broken = p.evaluate("[...document.images].filter(i => i.getClientRects().length && !i.naturalWidth).map(i => i.src)")
        check(not errs and not miss and not broken, f"{w}: no script errors, missing files or broken pictures {errs[:2]} {miss[:3]} {broken[:3]}")
        check(p.evaluate("document.documentElement.scrollWidth - innerWidth") == 0, f"{w}: no sideways scroll")
        check(p.locator("#cards > li").count() == len(c["speakers"]["people"]) and p.locator("#cards .in").count() == sum(1 for x in c["speakers"]["people"] if x["linkedin"]), f"{w}: every speaker has a card and a LinkedIn link")
        check(p.evaluate("[...document.querySelectorAll('.opts button')].filter(b => b.getClientRects().length).every(b => b.getBoundingClientRect().width > 220)"), f"{w}: track and workshop titles use the full column")
        form = c["hero"]["register"]; check(p.evaluate("f => [...document.querySelectorAll('.btn:not(.line)')].every(a => a.href === f)", form), f"{w}: every Register button opens the registration form")
        for n, t in enumerate(c["fees"]["tiers"]): check(f"{float(t['price']) * 1.05:.2f}" in p.locator(".pass").nth(n).inner_text(), f"{w}: {t['name']} shows its total with VAT")
        p.evaluate("scrollTo(0, 0)"); p.locator(".card").first.click(); p.wait_for_timeout(600); o = p.evaluate("document.querySelector('#sheet').open"); p.go_back(); p.wait_for_timeout(400)
        check(o and not p.evaluate("document.querySelector('#sheet').open") and p.url.startswith(C), f"{w}: a speaker opens, the Back button closes it")
        if w < 900: p.locator(".seg label").nth(1).click()
        p.locator("[data-w]").first.click(); p.wait_for_timeout(400); href = p.locator("#sheet a.li").get_attribute("href"); p.goto(A.base + "/conference/" + href); check("workshop" in p.content().lower() and p.locator("h1").count() > 0, f"{w}: a workshop opens and links to its own page")
        for a in ("p-prof-james-gazzard", "acx-day-2", "registration", "sponsorship", "track-3"):
            q = cx.new_page(); q.goto(C + "#" + a); q.wait_for_timeout(700); y = q.evaluate("a => (r => r.height ? Math.round(r.top) : -999)(document.getElementById(a).getBoundingClientRect())", a); check(0 <= y < h * .75, f"{w}: #{a} lands on screen ({y}px from the top)"); q.close()
        if A.shots: p.goto(C); p.wait_for_timeout(500); p.screenshot(path=os.path.join(A.shots, f"conference-{w}.png"))
        cx.close()
    p = b.new_context(java_script_enabled=False, viewport={"width": 1440, "height": 900}).new_page(); p.goto(C)
    check(p.is_visible("#acx-day-1") and p.is_visible("#acx-day-2") and p.is_visible("#registration"), "without JavaScript the programme and fees are readable")
    b.close()
print("CONFERENCE_OK" if not bad else f"CONFERENCE_FAILED {len(bad)}"); sys.exit(bool(bad))
