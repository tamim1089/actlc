"""Make the pages light for the live copy (used by tools/cloudflare.py; the repo files are not changed).

The old WordPress pages ask for about 100 scripts and 60-74 style files each. Nothing on the static site uses most of them.
Here each page keeps only the scripts in KEEP_SRC / KEEP_INLINE, and all its styles become one file with the rules that
can match something on that page. Our own styles (actlc-assets/, conference/) are copied whole."""
import base64, hashlib, os, posixpath, re
from html.parser import HTMLParser

KEEP_SRC = re.compile(r"actlc-assets/|conference/assets/|nextend-smart-slider3-pro/|^https?://|^//")
# gtag/GTM = visitor counts; _N2 = slider; acx = ours; buttonWrap = back to top; lazyload = background pictures; replacements = phone number
KEEP_INLINE = re.compile(r"_N2|acx|gtm\.start|gtag\(|buttonWrap|lazyloadRunObserver|replacements")
SCRIPT = re.compile(r"<script\b([^>]*)>(.*?)</script>", re.S)
SHEET = re.compile(r"<link\b[^>]*\brel=[\"']stylesheet[\"'][^>]*>|<style\b([^>]*)>(.*?)</style>|<noscript>.*?</noscript>", re.S)


def attr(tag, name):
    m = re.search(r"\b%s=(\"([^\"]*)\"|'([^']*)')" % name, tag)
    return (m[2] if m[2] is not None else m[3]) if m else None


def blocks(css):
    """Split css into (head, body) pairs; body is None for statements such as @import."""
    i, n, start, out = 0, len(css), 0, []
    while i < n:
        c = css[i]
        if c in "\"'":
            i += 1
            while i < n and css[i] != c: i += 2 if css[i] == "\\" else 1
        elif c == "\\": i += 1
        elif c == "(" and css[max(0, i - 3):i].lower() == "url":
            i = css.find(")", i) if css[i + 1:i + 2] not in "\"'" else i
            if i < 0: break
        elif c == ";": out.append((css[start:i].strip(), None)); start = i + 1
        elif c == "}": start = i + 1
        elif c == "{":
            head, j, depth = css[start:i].strip(), i + 1, 1
            while j < n and depth:
                d = css[j]
                if d in "\"'":
                    j += 1
                    while j < n and css[j] != d: j += 2 if css[j] == "\\" else 1
                elif d == "\\": j += 1
                elif d == "(" and css[j - 3:j].lower() == "url" and css[j + 1:j + 2] not in "\"'": j = css.find(")", j)
                elif d == "{": depth += 1
                elif d == "}": depth -= 1
                j += 1
            out.append((head, css[i + 1:j - 1])); start = i = j; continue
        i += 1
    return out


def split_commas(sel):
    out, depth, cur = [], 0, ""
    for c in sel:
        if c in "([": depth += 1
        elif c in ")]": depth -= 1
        if c == "," and not depth: out.append(cur); cur = ""
        else: cur += c
    return out + [cur]


class Page(HTMLParser):
    """The tags, ids and classes of one page, and the words its scripts contain (scripts can add those later)."""
    VOID = set("area base br col embed hr img input link meta source track wbr".split())
    def __init__(self, html, js):
        super().__init__(); self.kinds, self.open, self.memo = {}, [], {}; self.root = frozenset()
        self.feed(re.sub(r"<script\b.*?</script>|<style\b.*?</style>", "", html, flags=re.S | re.I))
        self.js = set(re.findall(r"[\w-]+", js))
    def handle_starttag(self, tag, attrs):
        a = dict(attrs); me = frozenset([tag] + ["." + c for c in (a.get("class") or "").split()] + (["#" + a["id"]] if a.get("id") else []))
        up = self.open[-1][1] if self.open else frozenset()
        if tag in ("html", "body"): self.root |= me                    # browsers put every visible element inside these, wherever the file has it
        self.kinds.setdefault(me, set()).add(up)                       # up: everything its ancestors are called
        if tag not in self.VOID: self.open.append((tag, up | me))
    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)
        if tag not in self.VOID: self.open.pop()
    def handle_endtag(self, tag):
        for i in range(len(self.open) - 1, -1, -1):
            if self.open[i][0] == tag: del self.open[i:]; break
    def part(self, text):
        """One compound such as a.btn:hover -> the names an element must have; None when a script could supply it."""
        names = [re.sub(r"\\(.)", r"\1", n) for n in re.findall(r"[.#](?:\\.|[\w-]|[^\x00-\x7f])+", text)]
        tag = re.match(r"[a-zA-Z][\w-]*", text)
        fixed = [n for n in names if n[1:] not in self.js]
        if names and not fixed: return None
        return set(fixed) | ({tag[0].lower()} if tag and tag[0].lower() not in self.js else set())
    def has(self, sel):
        sel = re.sub(r":(?:not|is|where|has|nth-[\w-]+|matches|-webkit-any|-moz-any|lang|dir|host|slotted|part)\((?:[^()]|\((?:[^()]|\([^()]*\))*\))*\)", "", sel)
        sel = re.sub(r"::?[\w-]+(?:\([^()]*\))?", "", re.sub(r"\[(?:\"[^\"]*\"|'[^']*'|[^\]])*\]", "", sel)).strip()
        if sel in self.memo: return self.memo[sel]
        parts = [self.part(x) for x in re.split(r"\s*[>+~\s]\s*", sel) if x and x != "*"]
        side = re.search(r"[+~]", sel); last, rest = (parts[-1], parts[:-1]) if parts else (set(), [])
        need = set().union(*[x for x in rest if x]) if rest and not side else set()   # brothers are only checked for existing
        ok = all(x is None or any(x <= k for k in self.kinds) for x in parts)
        if ok and last is not None and need and None not in rest: ok = any(last <= k and any(need <= u | self.root for u in ups) for k, ups in self.kinds.items())
        self.memo[sel] = ok; return ok


def purge(css, page):
    out = []
    for head, body in blocks(css):
        low = head.lower()
        if body is None:
            if low.startswith("@import"): out.append(head + ";")
        elif low.startswith(("@media", "@supports", "@layer", "@container")):
            inner = purge(body, page)
            if inner: out.append(f"{head}{{{inner}}}")
        elif head.startswith("@"): out.append(f"{head}{{{body}}}")
        else:
            keep = [x.strip() for x in split_commas(head) if page.has(x)]
            if keep and body.strip(): out.append(f"{','.join(keep)}{{{body.strip()}}}")
    return "".join(out)


def rebase(css, folder):
    def one(m):
        q, u = m[1] or "", m[2].strip()
        if re.match(r"(?:data:|https?:|//|/|#)", u): return m[0]
        return f"url({q}/{posixpath.normpath(posixpath.join(folder, u))}{q})"
    return re.sub(r"url\(\s*([\"']?)([^\"')]+)\1\s*\)", one, css)


def drop_unused_frames(css, html):
    frames = re.compile(r"@(?:-\w+-)?keyframes\s+([\w-]+)")
    rest = " ".join(h + (b or "") for h, b in blocks(css) if not frames.match(h)) + html
    used = set(re.findall(r"[\w-]+", rest))
    return "".join((f"{h}{{{b}}}" if b is not None else h + ";") for h, b in blocks(css) if not frames.match(h) or frames.match(h)[1] in used)


def fonts(css, html, js, root, out):
    """Drop @font-face rules for families nothing asks for or letters the page never shows; fonts pasted into the css become files."""
    parts, text = blocks(css), html + js; rest = " ".join(h + (b or "") for h, b in parts if h != "@font-face") + html
    asked = {x.strip(" \"'").lower() for m in re.findall(r"font(?:-family)?\s*:\s*([^;}]+)", rest) for x in re.sub(r"^.*?(?=[\"']|\b[A-Za-z][\w-]*\s*,)", "", m).split(",") + m.split(",")}
    asked |= {x.strip(" \"'").lower() for m in re.findall(r"--[\w-]+\s*:\s*([^;}]+)", rest) for x in m.split(",")}; asked = {re.sub(r"\s*!important$", "", x).strip(" \"'") for x in asked}
    blob, letters = " ".join(asked), {ord(c) for c in text}; keep, seen = [], {}
    for i, (h, b) in enumerate(parts):
        if h != "@font-face": continue
        fam = re.search(r"font-family\s*:\s*[\"']?([^;\"']+)", b)[1].strip().lower(); rng = re.search(r"unicode-range\s*:\s*([^;}]+)", b)
        if fam not in blob: continue
        if rng and "/conference/" not in b:
            spans = [x.strip()[2:].split("-") for x in rng[1].split(",")]
            if not any(int(x[0].replace("?", "0"), 16) <= c <= int(x[-1].replace("?", "F"), 16) for x in spans for c in letters): continue
        key = (fam, *(re.sub(r"\s+", "", (re.search(p + r"\s*:\s*([^;}]+)", b) or ["", ""])[1]) for p in ("font-weight", "font-style", "unicode-range")))
        if key in seen: keep.remove(seen[key])                     # the later of two equal rules is the one browsers use
        seen[key] = i; keep.append(i)
    def data(m):
        raw = base64.b64decode(m[2] + "=" * (-len(m[2]) % 4)); ext = next((e for k, e in (("woff2", "woff2"), ("woff", "woff"), ("opentype", "otf"), ("svg", "svg")) if k in m[1]), "ttf")
        name = f"actlc-assets/b/{hashlib.sha256(raw).hexdigest()[:12]}.{ext}"; open(os.path.join(out, name), "wb").write(raw); return f"url(/{name})"
    txt = []
    for i, (h, b) in enumerate(parts):
        if h == "@font-face":
            if i not in keep: continue
            b = re.sub(r"url\([\"']?data:([^;,]*(?:;charset=[^;,]*)?);base64,([A-Za-z0-9+/=]+)[\"']?\)", data, b)
        txt.append(f"{h}{{{b}}}" if b is not None else h + ";")
    return "".join(txt)


ICONS = "e803 e826 e828 e8a0 e95d eda9 edb1 edbf ee5c ee69 ee6d ee7a eea7 eebf eeee eefc ef10 ef3e ef52 ef54 ef5a".split()   # in actlc-assets/fonts/bb-icons.woff2
INTER = "inter-ucc73fwrk3iltehus_nvmrmxcp50sjia1zl7.woff2"
SMALL = """@font-face{font-family:bb-icons;font-weight:400;font-style:normal;font-display:block;src:url(/actlc-assets/fonts/bb-icons.woff2) format("woff2");unicode-range:%s}"""


def slider(html):
    """Home: the first picture is asked for at once, unused animation code goes, and phones (which never show the slider) skip it all."""
    if "n2-ss-slider" not in html: return html
    src = [m for m in re.finditer(r'<script\b[^>]*src="([^"]*nextend-smart-slider3-pro/[^"]*)"[^>]*></script>\s*', html)]
    urls = [m[1] for m in src if not ("backgroundanimation" in m[1] and '"bgAnimations":0' in html)]
    for m in reversed(src): html = html[:m.start()] + html[m.end():]
    wide = "(min-width:761px)"
    pic = re.search(r'class="n2-ss-slide-background-image".*?</picture>', html, re.S)[0]
    avif = {m[1]: m[2] for m in re.finditer(r'<source class="acx-src"(?: media="([^"]*)")? type="image/avif" srcset="([^" ]+)"/>', pic)}
    head = (f'<link rel="preload" as="image" type="image/avif" fetchpriority="high" media="(min-width:761px) and (max-width:1200px)" href="{avif["(max-width: 1200px)"]}">'
            f'<link rel="preload" as="image" type="image/avif" fetchpriority="high" media="(min-width:1201px)" href="{avif[None]}">'
            + "".join(f'<link rel="preload" as="script" media="{wide}" href="{u}">' for u in urls)
            + f'<script>!function(){{var m=matchMedia("{wide}"),f=0;function g(){{if(m.matches&&!f){{f=1;{urls!r}.forEach(function(u){{var s=document.createElement("script");s.src=u;s.async=true;document.head.appendChild(s)}})}}}}g();m.addEventListener("change",g)}}()</script>')
    return html.replace("<!--css-->", head + "<!--css-->", 1)   # before the styles: a script after them would wait for them if "<!--css-->" in html else html


def slim(html, page, root, out):
    """html of one page -> the light html; writes its css file under out/actlc-assets/b/."""
    folder = posixpath.dirname(page); js = []; os.makedirs(os.path.join(out, "actlc-assets/b"), exist_ok=True)
    def script(m):
        a, body = m.groups(); src, kind = attr(a, "src"), attr(a, "type") or ""
        if src:
            if not KEEP_SRC.search(re.sub(r"^(\.\./)+", "", src)): return ""
            f = os.path.join(root, posixpath.normpath(posixpath.join(folder, src.split("?")[0])))
            if os.path.isfile(f): js.append(open(f, encoding="utf-8", errors="replace").read())
            return m[0]
        if "json" in kind or kind == "speculationrules": return m[0]
        if kind in ("", "text/javascript", "module") and KEEP_INLINE.search(body) and "mec_interval" not in body and "BP_Nouveau" not in body:
            js.append(body)
            if "gtm.start" in body:      # the visitor counter waits until the page is finished
                body = re.sub(r"/\*.*?\*/|^\s*//.*$", "", body, flags=re.S | re.M); return ('<script>!function(){function go(){setTimeout(function(){%s},0)}function ready(){document.prerendering?document.addEventListener("prerenderingchange",go,{once:true}):go()}addEventListener("load",ready)}()</script>' % body)
            return m[0]
        return ""
    html = SCRIPT.sub(script, html)
    html = re.sub(r'(<body\b[^>]*\bclass=")([^"]*)"', lambda m: m[1] + " ".join(c for c in m[2].split() if c != "no-js") + ' js bb-page-loaded"', html, count=1).replace(" bb-primary-overflow", "")   # the old theme script set these
    words = Page(html, " ".join(js))
    css, first = [], [None]
    def sheet(m):
        t = m[0]
        if t.startswith("<noscript"): return "" if "stylesheet" in t else t
        if t.startswith("<style"):
            body, own, media = m[2], "acx" in (attr(m[1] or "", "id") or ""), attr(m[1] or "", "media"); base = folder
        else:
            href = attr(t, "href"); media = attr(t, "media")
            if re.match(r"https?:|//", href): return t
            f = posixpath.normpath(posixpath.join(folder, href.split("?")[0])); base = posixpath.dirname(f)
            if not os.path.isfile(os.path.join(root, f)): return ""
            body = open(os.path.join(root, f), encoding="utf-8", errors="replace").read(); own = f.startswith(("actlc-assets/", "conference/"))
        if media == "print": return ""
        body = re.sub(r"/\*.*?\*/", "", body, flags=re.S); body = re.sub(r"@charset[^;]*;", "", body)
        body = rebase(body if own else purge(body, words), base).replace("\ufeff", "")
        if body.strip(): css.append(f"@media {media}{{{body}}}" if media and media != "all" else body)
        if first[0] is None: first[0] = 1; return "<!--css-->"
        return ""
    html = SHEET.sub(sheet, html)
    html = re.sub(r'<link\b[^>]*rel="(?:preload|prefetch)"[^>]*as="(?:style|script)"[^>]*>', "", html)
    html = slider(html)
    text = fonts(drop_unused_frames("\n".join(css), html), html, " ".join(js), root, out) + SMALL % ",".join("U+" + x for x in ICONS)
    text = re.sub(r"url\([\"']?[^)\"']*" + INTER + r"[\"']?\)", "url(/actlc-assets/fonts/inter.woff2)", text)
    name = f"actlc-assets/b/{hashlib.sha256(text.encode()).hexdigest()[:12]}.css"
    open(os.path.join(out, name), "w", encoding="utf-8").write(text)
    html = html.replace("<!--css-->", f'<link rel="preload" href="/{name}" as="style"><link rel="stylesheet" href="/{name}">', 1)
    return html, len(text)
