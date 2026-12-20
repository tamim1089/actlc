#!/usr/bin/env python3
"""Make the copy of the site that goes to Cloudflare Pages.

    python3 tools/cloudflare.py OUT_DIR
    npx wrangler pages deploy OUT_DIR --project-name actlc --branch main

Only the folders in KEEP are copied, so working folders (speaker files, tools, spreadsheets) never go online.
In the copy, links drop "index.html" (Cloudflare would answer each one with a redirect first). The repo keeps the full
names, because the pages are also opened straight from disk."""
import json, os, re, shutil, subprocess, sys

from slim import slim

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
KEEP = ("actlc-assets", "bolg", "conference", "events", "events-main", "experts", "founding-members", "groups", "news-feed",
        "registration", "resources", "wp-admin", "wp-content", "wp-includes", "wp-json")
YEAR, MONTH = "public, max-age=31536000, immutable", "public, max-age=2592000"
# Cloudflare joins the values when two rules match one file, so no file may match two Cache-Control rules.
# Anything without a rule is checked on every visit (Cloudflare's default), which is what the pages need.
HEADERS = f"""/*
  X-Content-Type-Options: nosniff
  Referrer-Policy: strict-origin-when-cross-origin
  Strict-Transport-Security: max-age=31536000
https://:project.pages.dev/*
  X-Robots-Tag: noindex
""" + "".join(f"{p}\n  Cache-Control: {c}\n" for p, c in (
    ("/actlc-assets/img/*", YEAR), ("/actlc-assets/b/*", YEAR), ("/actlc-assets/:file.css", YEAR), ("/actlc-assets/:file.js", YEAR),
    ("/conference/assets/:file.css", YEAR), ("/conference/assets/:file.js", YEAR),
    ("/actlc-assets/fonts/*", MONTH), ("/conference/assets/fonts/*", MONTH),
    ("/wp-includes/*", MONTH), ("/wp-content/plugins/*", MONTH), ("/wp-content/themes/*", MONTH),
    ("/actlc-assets/logos/*", "public, max-age=86400"), ("/actlc-assets/photos/*", "public, max-age=86400"),
    ("/conference/assets/img/*", "public, max-age=86400"), ("/wp-content/uploads/*", "public, max-age=86400")))
LINK = re.compile(r'((?:href|action)=")((?!https?:|//|mailto:|tel:|#)[^"?#]*?)index\.html(?=["?#])')
OWN = re.compile(r'(?:href|src)="((?:\.\./)*(?:conference/|actlc-)?assets/[^"?]+\.(?:css|js))"')


# Wide screens only: on a slow phone line the font would hold back the styles, and the first text shows later (measured: 0.15 s).
AHEAD = ('<link rel="preload" as="font" type="font/woff2" crossorigin media="(min-width:761px)" href="/conference/assets/fonts/sourcesans-latin.woff2">'
         '<link rel="preload" as="font" type="font/woff2" crossorigin media="(min-width:761px)" href="/conference/assets/fonts/newsreader-400.woff2">')
# The next page is fetched and drawn in the background as soon as someone points at (or touches) its link, so it opens at once.
# The home page is only fetched, because its slider plays an entrance that should start when people see it.
FILES = ["/*.pdf", "/*.ics", "/*/files/*", "/wp-content/*", "/wp-admin/*", "/*.php*"]
NEXT = '<script type="speculationrules">' + json.dumps({
    "prerender": [{"where": {"and": [{"href_matches": "/*"}, {"not": {"href_matches": ["/", "/index.html", *FILES]}}]}, "eagerness": "moderate"}],
    "prefetch": [{"where": {"href_matches": ["/", "/index.html"]}, "eagerness": "moderate"}]}, separators=(",", ":")) + "</script>"


def ahead(s):
    """Fonts asked for early, and the next page made ready before the click."""
    s = re.sub(r'<script type="speculationrules">.*?</script>\s*', "", s, flags=re.S)
    if "sourcesans-latin" in s or "/actlc-assets/b/" in s or "assets/style.css" in s: s = re.sub(r"(<meta charset=[^>]*>)", lambda m: m[1] + AHEAD, s, count=1, flags=re.I)
    return s.replace("</head>", NEXT + "</head>", 1)


def main(out):
    out = os.path.abspath(out)
    if os.path.exists(out): shutil.rmtree(out)
    names = subprocess.run(["git", "ls-files", "-co", "--exclude-standard", "-z", "--", *KEEP, "index.html", "404.html"],
                           cwd=ROOT, capture_output=True, check=True).stdout.decode().split("\0")
    n = size = links = 0
    for f in sorted(set(filter(None, names))):
        src = os.path.join(ROOT, f)
        if not os.path.isfile(src): continue
        dst = os.path.join(out, f); os.makedirs(os.path.dirname(dst), exist_ok=True)
        if f.endswith(".html") or f == "conference/assets/app.js":
            s = open(src, encoding="utf-8").read()
            s, k = LINK.subn(lambda m: m[1] + (m[2] or "./"), s); links += k
            s = re.sub(r'<script[^>]*cdn-cgi/scripts/[^>]*email-decode[^>]*></script>', "", s)   # Cloudflare keeps /cdn-cgi/ for itself
            s = re.sub(r'<script[^>]*src="[^"]*\.\./[^"]*www\.googletagmanager\.com/[^"]*"[^>]*></script>|<script[^>]*src="(?:\.\./)*www\.googletagmanager\.com/[^"]*"[^>]*></script>', "", s)   # never in the repo: a 404 on every page
            s = re.sub(r'https?:((?:\\?/){2})www\.ac-tlc\.org', r"https:\1ac-tlc.org", s)                  # www answers with a redirect
            for u in OWN.findall(s): print("no ?v= on", u, "in", f)
            if len(re.findall(r"<script[^>]+src=", s)) > 15: s, css = slim(s, f, ROOT, out); print(f"  {f}: {len(s) // 1024} KB page, {css // 1024} KB styles")
            if f.endswith(".html"): s = ahead(s)
            open(dst, "w", encoding="utf-8").write(s)
        else: shutil.copyfile(src, dst)
        n += 1; size += os.path.getsize(dst)
        if os.path.getsize(dst) > 25 * 2**20: sys.exit(f"{f} is over Cloudflare's 25 MiB limit")
    open(os.path.join(out, "_headers"), "w").write(HEADERS)
    print(f"{n} files, {size / 1e6:.0f} MB, {links} links shortened -> {out}")


if __name__ == "__main__": main(sys.argv[1])
