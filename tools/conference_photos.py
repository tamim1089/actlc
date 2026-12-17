"""Crop every conference portrait around the detected face, so all heads are the same size. Run after adding or changing a photo:
   python3 tools/conference_photos.py"""
import json, os, re
import cv2, numpy as np
from PIL import Image, ImageOps
SITE = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); OUT = os.path.join(SITE, "conference", "assets", "img")
c = json.load(open(os.path.join(SITE, "tools/conference.json"), encoding="utf-8"))
slug = lambda n: re.sub(r"[^a-z0-9]+", "-", re.sub(r"\b(dr|prof|ms|mr)\b\.?|,.*", "", n.lower())).strip("-")
casc = [cv2.CascadeClassifier(cv2.data.haarcascades + f) for f in ("haarcascade_frontalface_alt2.xml", "haarcascade_frontalface_default.xml")]
# centre x, centre y, face width as shares of the picture, where detection misses (veil, small face)
MANUAL = {"connie-mitchell": (.5, .4, .65)}   # detection fails on a face veil: use the whole photo
def face(im, s):
    if MANUAL.get(s): return tuple(v * (im.width if i != 1 else im.height) for i, v in enumerate(MANUAL[s]))
    k = min(1, 700 / max(im.size)); g = cv2.cvtColor(np.array(im.resize((int(im.width * k), int(im.height * k)))), cv2.COLOR_RGB2GRAY)
    for cc in casc:
        f = [x for x in cc.detectMultiScale(g, 1.05, 6, minSize=(40, 40)) if x[1] + x[3] / 2 < g.shape[0] * .7]
        if len(f): x, y, w, h = max(f, key=lambda r: r[2]); return (x + w / 2) / k, (y + h / 2) / k, w / k
def box(im, f, scale, ar, up):
    cx, cy, fw = f; w = fw * scale; h = w * ar; k = min(1, im.width / w, im.height / h); w *= k; h *= k
    x = min(max(0, cx - w / 2), im.width - w); y = min(max(0, cy - h * up), im.height - h); return tuple(round(v) for v in (x, y, x + w, y + h))
miss = []
for p in {slug(q["name"]): q for q in c["speakers"]["people"] + c["committee"]["people"]}.values():
    s = slug(p["name"]); im = ImageOps.exif_transpose(Image.open(os.path.join(SITE, "conference", p["photo"]))); bg = Image.new("RGBA", im.size, "white"); bg.alpha_composite(im.convert("RGBA")); im = bg.convert("RGB"); t = round(min(im.size) * .012); im = im.crop((t, t, im.width - t, im.height - t))  # some portraits arrive with a thin frame
    f = face(im, s)
    if not f: miss.append(s); f = (im.width / 2, im.height * .36, min(im.size) * .42)
    for tag, sc, ar, up, size in (("head", 1.75, 1, .5, 168), ("card", 2.35, 1.25, .40, 560)):
        b = box(im, f, sc, ar, up); im.crop(b).resize((size, round(size * ar)), Image.LANCZOS).save(os.path.join(OUT, f"{s}-{tag}.webp"), quality=86, method=6)
print("missed", miss)
