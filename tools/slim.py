"""Make the pages light for the live copy (used by tools/cloudflare.py; the repo files are not changed).

The old WordPress pages ask for about 100 scripts and 60-74 style files each. Nothing on the static site uses most of them.
Here each page keeps only the scripts in KEEP_SRC / KEEP_INLINE, and all its styles become one file with the rules that
can match something on that page. Our own styles (actlc-assets/, conference/) are copied whole."""
import hashlib, os, posixpath, re

KEEP_SRC = re.compile(r"actlc-assets/|conference/assets/|nextend-smart-slider3-pro/|^https?://|^//")
# gtag/GTM = visitor counts; _N2 = slider; acx = ours; buttonWrap = back to top; lazyload = background pictures; replacements = phone number
KEEP_INLINE = re.compile(r"_N2|acx|gtm\.start|gtag\(|buttonWrap|lazyloadRunObserver|replacements")
SCRIPT = re.compile(r"<script\b([^>]*)>(.*?)</script>", re.S)
SHEET = re.compile(r"<link\b[^>]*\brel=[\"']stylesheet[\"'][^>]*>|<style\b([^>]*)>(.*?)</style>|<noscript>.*?</noscript>", re.S)
NAME = re.compile(r"[.#]((?:\\.|[\w-]|[^\x00-\x7f])+)")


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


def can_match(sel, words):
    s = re.sub(r":(?:not|is|where|has)\((?:[^()]|\([^()]*\))*\)", "", sel); s = re.sub(r"\[[^\]]*\]", "", s)
    return all(re.sub(r"\\(.)", r"\1", m) in words for m in NAME.findall(s))


def purge(css, words):
    out = []
    for head, body in blocks(css):
        low = head.lower()
        if body is None:
            if low.startswith("@import"): out.append(head + ";")
        elif low.startswith(("@media", "@supports", "@layer", "@container")):
            inner = purge(body, words)
            if inner: out.append(f"{head}{{{inner}}}")
        elif head.startswith("@"): out.append(f"{head}{{{body}}}")
        else:
            keep = [x.strip() for x in split_commas(head) if can_match(x, words)]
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


def slim(html, page, root, out):
    """html of one page -> the light html; writes its css file under out/actlc-assets/b/."""
    folder = posixpath.dirname(page); js = []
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
                body = re.sub(r"/\*.*?\*/|^\s*//.*$", "", body, flags=re.S | re.M); return f'<script>addEventListener("load",function(){{setTimeout(function(){{{body}}},0)}})</script>'
            return m[0]
        return ""
    html = SCRIPT.sub(script, html)
    html = re.sub(r'(<body\b[^>]*\bclass=")([^"]*)"', lambda m: m[1] + " ".join(c for c in m[2].split() if c != "no-js") + ' js bb-page-loaded"', html, count=1).replace(" bb-primary-overflow", "")   # the old theme script set these
    words = set(re.findall(r"(?:[\w-]|[^\x00-\x7f])+", re.sub(r"<style\b.*?</style>", "", html, flags=re.S) + " ".join(js)))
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
    html = SHEET.sub(sheet, html); text = drop_unused_frames("\n".join(css), html)
    name = f"actlc-assets/b/{hashlib.sha256(text.encode()).hexdigest()[:12]}.css"
    os.makedirs(os.path.join(out, "actlc-assets/b"), exist_ok=True); open(os.path.join(out, name), "w", encoding="utf-8").write(text)
    html = re.sub(r'<link\b[^>]*rel="(?:preload|prefetch)"[^>]*as="(?:style|script)"[^>]*>', "", html)
    html = html.replace("<!--css-->", f'<link rel="preload" href="/{name}" as="style"><link rel="stylesheet" href="/{name}">', 1)
    return html, len(text)
